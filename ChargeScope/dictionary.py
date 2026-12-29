"""只读 MIX V2 字典。内置读取器只接受本项目核验过的 Intel 无符号子集。"""
import sys, re, hashlib, importlib
from pathlib import Path
from dataclasses import dataclass, field
from functools import lru_cache
from collections import Counter

ROOT = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent.parent))
MIX = '27930_2024_MIX_V2.dbc'
FILE = ROOT / MIX
HASH = '6180C91F8E2476A6A32AF765EC2679805DD90E63ED31E37A7CEC787DFE2A4F46'
OLD = ('BRM','BCP','BCS','BMV','BMT','BSP')
SM = {0x1035F456:'01 03 08 33 35 39 43 78 8A 93',0x103556F4:'02 04 09 12 36 3A 42 44 52 65 79 8B 94',
      0x1836F456:'05 07 31 51 61 64 66 71 75 76 81 83 86 88 92',0x183656F4:'06 32 62 63 72 73 74 77 82 84 85 87 89 91'}
CARRIER = {p:i for i,a in SM.items() for p in bytes.fromhex(a)}
LM = {0x11:(57,5000),0x21:(10,5000),0x22:(14,5000),0x23:(18,5000),0x24:(30,5000),
      0x34:(18,1000),0x37:(10,1000),0x38:(36,1000),0x41:(196,10000)}
MODULES = ('功能协商','参数配置','鉴权','预约','输出回路检测','供电模式','预充及能量传输','结束')
def attrs(obj):
    return {n:a.value for n,a in obj.dbc.attributes.items()} if obj.dbc else {}

@dataclass
class Signal:
    name:str
    start:int
    length:int
    scale:float
    offset:float
    minimum:float
    maximum:float
    unit:str
    receivers:list
    selector:bool=False
    mux:tuple=()
    comment:str=''
    choices:dict=field(default_factory=dict)
    attr:dict=field(default_factory=dict)
    @property
    def label(self):
        text=self.comment.split('：',1)[-1]
        return re.split('[，。；（]',text)[0][:26] or self.name

@dataclass
class Definition:
    frame_id:int
    name:str
    length:int
    sender:str
    signals:list=field(default_factory=list)
    comment:str=''
    attr:dict=field(default_factory=dict)
    @property
    def logical(self):
        return self.name in OLD or self.name.startswith('LM_') and self.frame_id<256
    @property
    def title(self):
        if self.name in OLD or '附录M表' in self.comment:
            return re.split('[，。（]',re.sub(r'^.*?表M\.\d+，','',self.comment))[0]
        if self.name.endswith('VersionNegotiation'):
            return ('车辆' if self.sender=='EVCC' else '充电机')+'版本协商'
        return self.comment.split('（')[0].split('，')[0][:25]
    def branch(self,x):
        return self.branches.get(x,self.common)
    def prepare(self):
        self.signals.sort(key=lambda s:s.start)
        self.common=[s for s in self.signals if not s.mux]
        self.branches={k:[s for s in self.signals if not s.mux or k in s.mux]
                       for k in {x for s in self.signals for x in s.mux}}
        if self.branches and not any(s.selector and s.start==0 and s.length==8 for s in self.common):
            raise ValueError(self.name+' 复用选择器缺失')
        for k,signals in (self.branches or {None:self.common}).items():
            used=0
            for s in signals:
                mask=((1<<s.length)-1)<<s.start
                if used&mask or mask.bit_length()>self.length*8 or not s.length:
                    raise ValueError(f'{self.name} {k} {s.name} 位重叠或越界')
                used|=mask
            if self.frame_id in LM and used.bit_count()!=self.length*8:
                raise ValueError(self.name+' 有未定义位')
    def encode_raw(self,values,selector=0):
        if self.branches and selector not in self.branches:
            raise ValueError('无此复用分支')
        raw=(1<<(8*self.length))-1
        for s in self.branch(selector):
            n=selector if s.selector else values.get(s.name,s.attr.get('GenSigStartValue'))
            if n is not None:
                if not 0<=n<1<<s.length: raise ValueError(s.name+' 位宽')
                raw=(raw & ~(((1<<s.length)-1)<<s.start)) | n<<s.start
        return raw.to_bytes(self.length,'little')

class Database:
    def __init__(self,path=FILE,offline=True):
        blob=path.read_bytes()
        try: text=blob.decode('utf-8-sig')
        except UnicodeError as e: raise ValueError(f'{path} 不是有效的 MIX V2 UTF-8 文件，{e}') from e
        if hashlib.sha256(blob).hexdigest().upper()!=HASH:
            raise ValueError(f'{path} 与核验过的 MIX V2 文件 SHA-256 不符，已停止解码')
        self.nodes={n:int(v) for n,v in re.findall(r'BA_ "NmStationAddress" BU_ (\w+) (\d+);',text)}
        self.by_id={}
        self.native=None
        if offline:
            self.backend='内置 MIX V2 快速解析器'
            self.parse(text)
        else:
            # 运行时默认使用无第三方依赖的内置解析器；cantools 只用于可选交叉核验。
            # 动态导入也避免单文件程序无谓打包整套 cantools 及其间接依赖。
            cantools=importlib.import_module('cantools')
            self.backend='cantools '+cantools.__version__
            self.native=cantools.database.load_file(path,encoding='utf-8-sig',strict=True)
            self.protocol=attrs(self.native)['ProtocolType']
            for m in self.native.messages:
                if not m.is_extended_frame: raise ValueError(m.name)
                d=Definition(m.frame_id,m.name,m.length,m.senders[0],comment=m.comment,attr=attrs(m))
                for s in m.signals:
                    if s.byte_order!='little_endian' or s.is_signed: raise ValueError(s.name)
                    d.signals.append(Signal(s.name,s.start,s.length,s.scale,s.offset,s.minimum,s.maximum,
                        s.unit or '',s.receivers,s.is_multiplexer,tuple(sorted(set(s.multiplexer_ids or []))),
                        s.comment,{int(k):str(v) for k,v in (s.choices or {}).items()},attrs(s)))
                self.by_id[d.frame_id]=d
        self.named={d.name:d for d in self.by_id.values()}
        self.pgi={}
        self.pgn={}
        for d in self.by_id.values():
            d.prepare()
            if d.frame_id in SM:
                for p,title in d.signals[0].choices.items():
                    self.pgi[p]=title.partition(' ')[2] or title
            if d.frame_id in LM: self.pgi[d.frame_id]=d.title
            if d.name in OLD:self.pgn[(d.frame_id>>8)&0x3ff00]=d
        if len(self.named)!=44 or sum(len(m.signals) for m in self.named.values())!=1254:
            raise ValueError('MIX V2 数量异常')
        # 重名的两组 LM / TP 字段按物理报文区分，保留原始信号名。
        names=Counter(s.name for m in self.by_id.values() for s in m.signals)
        self.catalog={}
        for m in self.by_id.values():
            for s in m.signals:
                s.curve_name=s.name if names[s.name]==1 else m.name+'.'+s.name
                self.catalog[s.curve_name,s.unit]=(m,s)
    def parse(self,text):
        self.protocol=re.search(r'BA_ "ProtocolType" "(\w+)";',text)[1]
        targets={}
        for line in text.splitlines():
            if line.startswith('BO_ '):
                key,name,size,sender=line.split()[1:]
                if not int(key)&0x80000000: raise ValueError(name+' 缺扩展位')
                d=Definition(int(key)&0x1fffffff,name[:-1],int(size),sender)
                if d.frame_id in self.by_id: raise ValueError('重复 ID')
                self.by_id[d.frame_id]=targets[key]=d
            elif line.startswith(' SG_ '):
                m=re.fullmatch(r' SG_ (\w+) ?(M|m\d+)?\s*:\s*(\d+)\|(\d+)@1\+ \(([^,]+),([^)]+)\) \[([^|]+)\|([^]]+)\] "([^"]*)" (\w+)\s*',line)
                if not m:raise ValueError('不支持的信号定义 '+line)
                n,k,start,bits,a,b,lo,hi,unit,rc=m.groups()
                s=Signal(n,int(start),int(bits),float(a),float(b),float(lo),float(hi),unit,[rc],k=='M',
                         (int(k[1:]),) if k and k.startswith('m') else ())
                d.signals.append(s)
                targets[key,n]=s
            elif line.startswith('CM_ BO_ '):
                _,_,key,cm=line.split(maxsplit=3)
                targets[key].comment=cm[1:-2]
            elif line.startswith('CM_ SG_ '):
                _,_,key,n,cm=line.split(maxsplit=4)
                targets[key,n].comment=cm[1:-2]
            elif line.startswith('BA_ '):
                t=line.rstrip(';').split()
                if t[2] in ('BO_','SG_'):
                    obj=targets[t[3]] if t[2]=='BO_' else targets[t[3],t[4]]
                    obj.attr[t[1].strip('"')]=int(t[-1])
            elif line.startswith('VAL_ '):
                _,key,n,data=line.split(maxsplit=3)
                targets[key,n].choices={int(k):v for k,v in re.findall(r'(-?\d+) "([^"]*)"',data)}
            elif line.startswith('SG_MUL_VAL_ '):
                _,key,n,sel,ranges=line.rstrip(';').split()
                low,high=map(int,ranges.split('-'))
                if not targets[key,sel].selector: raise ValueError(sel)
                targets[key,n].mux=tuple(range(low,high+1))
@lru_cache(maxsize=1)
def database():
    return Database(offline=True)
