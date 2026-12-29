"""纯离线帧流 → 逻辑行、不可变状态和时序索引。"""
from __future__ import annotations
from collections import defaultdict
from dataclasses import dataclass,field,replace
from datetime import date
from bisect import bisect_right
from math import isfinite
import can
from .dictionary import database, LM, SM, CARRIER, OLD, Definition, Signal
from . import stops

PHASES=('版本协商','功能协商','参数配置','鉴权','预约','回路检测','供电','预充','能量传输','中止','结束')
OLD_PHASES=('握手','辨识','参数配置','充电准备','充电','中止','结束')
LEGACY={n:k for k,group in zip(OLD_PHASES,('CHM BHM','CRM BRM','BCP CML CTS','BRO CRO',
        'BCL BCS CCS BSM BMV BMT BSP','BST CST','BSD CSD')) for n in group.split()}
FILTERS=('全部类型','原始帧','整包','分帧','中止','异常','接收 Rx','发送 Tx','仅应用层')
def channel(c):
    if c is None:return '未标通道'
    return f'CAN {c+1}' if isinstance(c,int) else str(c)
def u16(data):
    return int.from_bytes(data[:2],'little')
def ident(fid):
    return f'{fid:08X}'
def display_text(buf):
    data=buf.rstrip(b'\xff\x00 ')
    return ''.join(chr(b) if 32<=b<127 else f'\\x{b:02x}' for b in data) or '未提供'

@dataclass(frozen=True,slots=True)
class Snapshot:
    protocol:str='—'
    stage:str='—'
    pending:str=''
    voltage:float|None=None
    current:float|None=None
    soc:float|None=None
    paused:bool=False
    reverse:bool=False
    reason:str=''
    switches:tuple=(None,)*5
    allow:tuple=(None,None)
    handshake:tuple=(None,None)
    @property
    def flowing(self):
        return self.stage in ('能量传输','充电') and not self.paused

@dataclass(slots=True)
class Value:
    s:Signal
    raw:int
    text:str
    number:float|None=None
    @property
    def plot(self):
        if self.number is not None:return self.number
        if self.text.startswith(('不可信','无效','超出','未定义','未提供','可选项全','保留','预留','数据异常','参数无效','数据无效')) or any(t in self.text for t in ('（不可信）','（未定义）','不宜填 FF')):
            return None
        if self.s.name.endswith('BCD'):return int(self.text) if self.text.isdigit() else None
        if self.raw in self.s.choices or self.s.selector:return self.raw
        return round(self.raw*self.s.scale+self.s.offset,10)
    @property
    def full(self):
        return f'{self.s.name} · {self.s.label} = {self.text} [0x{self.raw:0{(self.s.length+3)//4}X}]'

def cts_fields(data):
    """压缩 BCD 的每个半字节和日期时间本身都必须有效。"""
    values=[f'{x:02X}' if x%16<10 and x//16<10 else '无效 BCD' for x in data[:7]]
    for i,(low,high) in enumerate(((0,59),(0,59),(0,23),(1,31),(1,12))):
        if i<len(values) and values[i].isdigit() and not low<=int(values[i])<=high:
            values[i]='无效时间'
    if len(values)==7 and all(x.isdigit() for x in values[3:]):
        try:
            date(int(values[5]+values[6]),int(values[4]),int(values[3]))
        except ValueError:
            values[3:]=['无效日期']*4
    return values

def decode(msg,data):
    result=[]
    bits=int.from_bytes(data,'little')
    if msg.name=='CTS':clock=cts_fields(data)
    for s in msg.branch(data[0] if data else None):
        if s.start+s.length>8*len(data):continue
        mask=(1<<s.length)-1
        x=(bits>>s.start)&mask
        text=s.choices.get(x)
        number=None
        if msg.name=='BRM' and s.start>=64 and x==mask and not s.name.startswith('SPN2576_BuildYear'):
            text='预留（全 1）' if s.name.endswith('Approval') else '未提供（全 1）'
        elif msg.name=='BRM' and s.name.startswith('SPN2576_BuildYear') and data[44:46]==b'\xff\xff':
            text='未提供（全 1）'
        elif msg.name=='BRM' and s.name in ('SPN2571_Month','SPN2571_Day','SPN2576_BuildMonth','SPN2576_BuildDay','SPN2576_BuildNo','SPN2576_Approval') and (x==0 or 'Month' in s.name and x>12 or 'Day' in s.name and x>31):
            text='超出表 M.11 范围'
        elif msg.name=='CRM' and s.name.endswith('AreaCode'):
            text=display_text(data[5:8])
        elif msg.name in ('BMV','BMT','BSP') and x==mask and (msg.name!='BMV' or data[2*(s.start//16):2*(s.start//16)+2]==b'\xff\xff'):
            text='可选项全 1（保留原码）'
        elif msg.name=='CTS':
            text=clock[s.start//8]
        elif msg.name=='LM_11' and s.start:
            if '未定义' in s.comment: text='保留'+('（应为 00）' if x else '')
            elif x: text='支持'+('（不宜填 FF）' if x==255 else '')
        elif msg.name in ('BST','CST') and s.length==2:
            text=('未置位',s.choices.get(1,'置位'),'不可信','未定义')[x]
        elif text is None:
            value=round(x*s.scale+s.offset,10)
            if s.name.endswith('BatteryType') or (s.choices and not s.unit and
                    not any(z in s.name for z in ('Count','Time','Delay','Slot','Number','Times','Version'))):
                text='未定义'
            elif (s.minimum is not None and value<s.minimum) or (s.maximum is not None and value>s.maximum):
                text='超出范围'
            else:
                text=f'{value:.12g}'+(' '+s.unit if s.unit else '')
                if s.unit:number=value
                if s.name.startswith('PGI41_PowerRatio') and x==255:text+='（表 E.3 无效码待核）'
        result.append(Value(s,x,text,number))
    return result

@dataclass(slots=True)
class Row:
    time:float
    frame:can.Message
    line:int
    data:bytes
    fid:int
    msg:Definition|None=None
    pgi:int|None=None
    kind:str='原始帧'
    title:str='未知报文'
    summary:str=''
    issues:list=field(default_factory=list)
    sources:tuple=()
    values:list=field(default_factory=list)
    snap:Snapshot=Snapshot()
    index:int=0
    @property
    def ch(self):return self.frame.channel
    @property
    def name(self):return self.msg.name if self.msg else '—'
    @property
    def stop(self):return self.pgi in (3,4) and self.fid in SM and self.pgi in self.msg.branches or self.name in ('BST','CST')
    @property
    def status(self):
        return '；'.join(self.issues) or ('中止' if self.stop else '重组完成 · 未判定确认' if self.sources else '—')
    @property
    def direction(self):return 'Rx' if self.frame.is_rx else 'Tx'
    @property
    def hex(self):return self.data.hex(' ').upper()
    @property
    def label(self):return f'PGI{self.pgi:02X} · {self.title}' if self.pgi is not None else self.title
    def matches(self,kind=0,ch=None,words=()):
        if ch is not None and ch!=self.ch:return False
        if kind and not (True,not self.sources,self.sources,self.kind=='分帧',self.stop,self.issues,
                         self.frame.is_rx,not self.frame.is_rx,self.msg and self.kind!='分帧')[kind]:return False
        if not words:return True
        text=' '.join([ident(self.fid),self.hex,self.data.hex(),self.name,self.label,self.status,self.snap.stage,self.summary,
              *(v.s.name+' '+v.s.label+' '+v.text for v in self.values)]).casefold()
        return all(w.casefold().removeprefix('0x') in text for w in words)

def describe(r):
    d,p,b,n=r.msg,r.pgi,r.data,r.name
    vals=r.values
    if r.stop:return stops.explain(b) if p else stops.legacy(d,b)
    if n in ('BEM','CEM'):
        return '；'.join(v.s.label+' '+v.text for v in vals if v.s.length==2)
    if n=='CTS' and len(b)==7:
        if any(v.text.startswith('无效') for v in vals):
            return '无效 BCD 日期或时间 · '+r.hex
        return f'{b[5]:02X}{b[6]:02X}-{b[4]:02X}-{b[3]:02X} {b[2]:02X}:{b[1]:02X}:{b[0]:02X} BCD'
    if n=='LM_11':
        return '、'.join(f'{m} '+('/'.join(str(k+1) for k,x in enumerate(b[1+j*8:9+j*8]) if x and "未定义" not in vals[1+j*8+k].s.comment) or '—')
                          for j,m in enumerate(stops.MODULES[1:]))
    if n=='LM_34':return 'EVIN '+display_text(b[1:])
    if n=='LM_37':return '生产商 '+display_text(b[1:])
    if n=='LM_38':return '运营商 '+display_text(b[1:10])+' · 设备接口 '+display_text(b[10:])
    if n=='BRM':
        year=int.from_bytes(b[44:46],'big')
        build='未提供' if b[41:46]==bytes([255])*5 else f'{year:04d}-{b[43]:02d}-{b[42]:02d} #{b[41]}' if 0<year<65535 and 1<=b[42]<=31 and 1<=b[43]<=12 and 0<b[41]<255 else '编译日期或流水号待核'
        return 'VIN '+display_text(b[24:41])+' · 厂商 '+display_text(b[8:12])+' · '+vals[0].text+' · 编译 '+build
    if n=='LM_41':return f'96 时段 · 首段 {vals[3].text} · 末段 {vals[-1].text}'
    if n=='BMV':
        return f'{len(vals)//2} 组 · 首项 {vals[0].text} · 末项 {vals[-2].text}'
    if n in ('BMT','BSP'):return f'{len(vals)} 组 · 首项 {vals[0].text} · 末项 {vals[-1].text}'
    if n.endswith('VersionNegotiation') and len(b)==8:
        note='转附录 M 条件' if b[1]==2 or b[1]==1 and b[2]<2 else '等待后续交互'
        return f'V{b[2]}.{b[3]}.{b[4]} · {vals[1].text} · {note}'
    return ' · '.join(v.text for v in vals if not v.s.selector and not v.s.name.endswith('_PGI'))

def advance(r):
    s=r.snap
    b,p,n=r.data,r.pgi,r.name
    old=n in LEGACY or n in ('BEM','CEM')
    protocol='附录 M' if old else 'V2'
    init=n in ('CHM','BHM') or n.endswith('VersionNegotiation')
    # r.snap 是当前协议自己的状态通道；另一协议的通道由 Trace 独立保存。
    if init and s.stage not in ('版本协商','握手') or n=='CRM' and s.stage not in ('握手','辨识'):
        # 新一轮握手重置阶段上下文，但 K1/K2/K5/K6 和电子锁属于物理观测，
        # 只有后续状态报文才能改变，不能因启发式分段而重新变成“未知”。
        s=Snapshot(protocol,switches=s.switches)
    changes={}
    if old:
        if n in LEGACY:changes['stage']=LEGACY[n]
        if n in ('BEM','CEM'):changes['reason']=r.summary
        if n in ('BSM','CCS'):
            val=next(v.raw for v in r.values if v.s.name.endswith('ChargeAllowed'))
            a=list(s.allow)
            a[int(n=='CCS')]=val if val in (0,1) else None
            changes.update(paused=0 in a,allow=tuple(a))
    elif init:
        starts=list(s.handshake)
        idx=int(r.msg.sender=='EVCC')
        if starts[idx] is None:starts[idx]=r.time
        start=starts[idx]
        changes.update(stage='版本协商',handshake=tuple(starts))
        if r.time-start>10:r.issues.append('版本协商首发起超过 10 s，核对附录 M 切换')
    elif p==1:
        stage={16:'功能协商',32:'参数配置',48:'鉴权',64:'预约',80:'回路检测',96:'供电',112:'预充',128:'结束'}.get(b[1])
        if not stage: r.issues.append('未知 FC')
        changes['pending']=f'{stage} / FDC {b[2]:02X}' if stage else ''
    elif p==2:
        if b[1]==170 and s.pending:changes['stage']=s.pending.split(' / ')[0]
        elif not s.pending:r.issues.append('未见阶段申请')
        changes['pending']=''
    elif p in (5,6,7):
        a=list(s.switches)
        j=2*(p-5)
        for x in b[1:2 if p==7 else 3]:
            a[j]={0:False,170:True}.get(x)
            j+=1
        changes['switches']=tuple(a)
    elif p in (8,9):changes['stage']='唤醒'
    elif p and p>=16:
        stage=PHASES[p>>4] if p<112 else '预充' if p in (0x71,0x72,0x81,0x82) else '能量传输' if p<144 else '结束'
        changes['stage']=stage
        if p in (0x78,0x79,0x8a,0x8b) and b[1] in (0,170): changes['paused']=b[1]==170
        if p==0x81 and b[2]<2: changes['reverse']=bool(b[2])
        if p in (0x83,0x84):changes['reverse']=True
        if p in (0x71,0x73,0x76,0x85,0x86):changes['reverse']=False
    if r.stop:changes.update(stage='中止',reason=r.summary,pending='')
    for v in r.values:
        if v.number is None:continue
        key=v.s.name
        if key.endswith(('_OutputVoltage','_MeasuredVoltage','_SystemVoltage','_SupplyVoltage')) or key in ('SPN3075_Voltage','SPN2822_Voltage'):
            changes['voltage']=v.number
        if key.endswith(('_MeasuredCurrent','_ChargeCurrent','_SupplyCurrent')) or key=='SPN3076_Current':
            if not (p==0x88 and s.reverse):changes['current']=v.number
        if key=='PGI88_DischargeCurrent' and s.reverse:changes['current']=v.number
        if key.endswith(('_SOC','_EndSOC')):changes['soc']=v.number
    return replace(s,**changes)

@dataclass
class Session:
    head:Row
    size:int
    count:int
    pgn:int|None=None
    parts:dict=field(default_factory=dict)
    limit:float=10
    assembled:Row|None=None
    def missing(self):
        return ','.join(str(i) for i in range(1,self.count+1) if i not in self.parts)
    def fail(self,reason):
        self.head.issues.append(reason+'，缺帧序号 '+(self.missing() or '无'))

class Trace:
    def __init__(self,frames,include_other=False):
        self.db=database()
        self.rows=[]
        self.times=[]
        self.curves=defaultdict(list)
        self.states={}
        self.lanes={}
        self.sessions={}
        self.finished={}
        self.starts=[]
        self.greetings={}
        self.rm={}
        self.last_urm={}
        ordered=list(enumerate(frames,1))
        if not ordered:raise ValueError('文件为空或未读到 CAN 报文')
        self.original_count=len(ordered)
        self.include_other=include_other
        if not include_other:
            ordered=[(line,f) for line,f in ordered if f.is_extended_id and not f.is_error_frame and
                     not f.is_remote_frame and f.arbitration_id in self.db.by_id]
            if not ordered:
                raise ValueError('文件中没有 MIX V2 数据库定义的报文；可勾选“其他报文”后重新载入')
        self.excluded_count=self.original_count-len(ordered)
        back=set()
        for i,(line,f) in enumerate(ordered):
            if not isfinite(f.timestamp):raise ValueError(f'第 {line} 帧时间无效')
            if i and f.timestamp<ordered[i-1][1].timestamp:back.add(line)
        ordered.sort(key=lambda x:x[1].timestamp)
        self.origin=ordered[0][1].timestamp
        self.count=len(ordered)
        for line,f in ordered:
            t=f.timestamp-self.origin
            # 标准帧、未知报文和未组完的分片也属于可筛选、可导出的通道。
            if f.channel not in self.states:self.states[f.channel]=Snapshot()
            self.lanes.setdefault(f.channel,{})
            r=Row(t,f,line,bytes(f.data),f.arbitration_id,snap=self.states[f.channel])
            if line in back:r.issues.append('原日志时间倒退，已稳定排序')
            for key,s in list(self.sessions.items()):
                if t-s.head.time>s.limit+1e-8:
                    s.fail('组包超时')
                    del self.sessions[key]
            r.index=len(self.rows)
            self.rows.append(r)
            self.times.append(t)
            self.mark_start(r)
            self.handle(r)
        for s in self.sessions.values():s.fail('文件结束，整包截断')
        self.duration=self.times[-1]
    def mark_start(self,r):
        """相邻协商帧与 V2 → CHM → CRM 回落链只记一次。按通道独立识别。"""
        f=r.frame
        if not f.is_extended_id or f.is_error_frame or f.is_remote_frame:return
        m=self.db.by_id.get(r.fid)
        if not m or m.length!=len(r.data) or f.dlc!=m.length:return
        rank=0 if m.name.endswith('VersionNegotiation') else {'CHM':1,'CRM':2}.get(m.name)
        if rank is None:return
        previous=self.greetings.get(r.ch)
        gap=0 if previous is None else r.time-previous[1]
        last=previous[0] if previous else -1
        before=previous[2] if previous else -1
        new=previous is None or rank<last or gap>10
        if previous and not new:
            # 同一会话的版本协商、握手、辨识属于同一段。离开握手后再出现起点即另起一段。
            new=any(x.ch==r.ch and (x.stop or x.snap.stage in ('功能协商','参数配置','鉴权','预约','回路检测','供电','预充','能量传输','结束','充电准备','充电'))
                    for x in self.rows[before+1:r.index])
            if last==rank and rank==2 and r.data[0]==0 and previous[3]==170:new=True
        if new:
            self.starts.append(r.index)
            for key in [k for k in self.sessions if k[0]==r.ch]:
                self.sessions.pop(key).fail('遇到下一段充电流程')
            for mapping in (self.rm,self.last_urm,self.finished):
                for key in [k for k in mapping if k[0]==r.ch]:del mapping[key]
        self.greetings[r.ch]=(rank,r.time,r.index,r.data[0])
    def index_values(self,r):
        for v in r.values:
            value=v.plot
            if value is not None:
                self.curves[r.ch,v.s.curve_name,v.s.unit].append((r.time,value,r.index))
    def at(self,t):
        return max(0,bisect_right(self.times,t)-1)
    def select(self,indices=None):
        if indices is None:return [r.frame for r in self.rows if not r.sources]
        ids={i for idx in indices for i in self.rows[idx].sources or (idx,)}
        return [self.rows[i].frame for i in sorted(ids)]
    def handle(self,r):
        f,b=r.frame,r.data
        if f.is_error_frame or f.is_remote_frame or not f.is_extended_id:
            r.title='错误帧' if f.is_error_frame else '远程帧' if f.is_remote_frame else '标准帧'
            if f.is_error_frame:r.issues.append('总线错误帧')
            return
        d=self.db.by_id.get(r.fid)
        if not d or d.logical:
            if d:r.issues.append('逻辑 ID 不作为物理帧解码')
            elif (r.fid>>16)&255 in (0x34,0x35,0x36,0x37,0xec,0xeb):r.issues.append('未知地址或方向、优先级错误')
            return
        r.msg=d
        r.title=d.title
        pf=(r.fid>>16)&255
        if pf in (0x34,0x37,0xeb,0xec):r.kind='分帧'
        if r.fid in SM and b:
            r.pgi=b[0]
            r.title=self.db.pgi.get(b[0],'未知 PGI')
            if b[0] not in d.branches:
                r.issues.append('方向或载体错误' if b[0] in CARRIER else '未知 PGI')
        r.values=decode(d,b)
        if len(b)!=d.length or f.dlc!=d.length:
            r.issues.append(f'长度错误，期望 {d.length} 字节，实收 {len(b)}，DLC {f.dlc}')
            if r.stop:r.summary=describe(r)
            return
        if r.kind=='分帧':
            self.index_values(r)
            self.transport(r,pf)
            return
        if r.fid in SM and b[0] not in d.branches:return
        protocol='附录 M' if d.name in LEGACY or d.name in ('BEM','CEM') else 'V2'
        r.snap=self.lanes[r.ch].get(protocol) or Snapshot(protocol)
        if d.name.endswith('_SM_URM'):
            rule=d.branch(b[0])[1].attr
            prev=self.last_urm.get((r.ch,b[0]))
            if prev and r.snap.stage not in ('中止','结束') and rule.get('PGITimeoutMs') and (r.time-prev.time)*1000>rule['PGITimeoutMs']+.01:
                r.issues.append('观测间隔超过报文超时值，需核对起止条件')
            self.last_urm[r.ch,b[0]]=r
        if d.name.endswith('_SM_RM'):
            key=(r.ch,b[0])
            if b[0] in (8,9) and b[1]==170:self.rm.pop((r.ch,17-b[0]),None)
            if key in self.rm and self.rm[key][0].data==b:
                prev,start=self.rm[key]
                total=next((s.attr['PGITxLimitMs'] for s in d.branch(b[0]) if 'PGITxLimitMs' in s.attr),0)
                if total and (r.time-start)*1000>total+.01:r.issues.append('未见确认，超过应用总限')
                r.summary=f'疑似重发，间隔 {(r.time-prev.time)*1000:.1f} ms · '
            else:start=r.time
            self.rm[key]=(r,start)
        self.apply(r)
    def apply(self,r):
        r.summary+=describe(r)
        if r.name in ('BEM','CEM'):
            flags={v.raw for v in r.values if v.s.length==2}
            if 1 in flags:r.issues.append('通信超时状态')
            if flags.intersection((2,3)):r.issues.append('含不可信或未定义的超时标志')
        if '互斥' in r.summary:r.issues.append('互斥原因同时置位')
        if '标准未定义' in r.summary:r.issues.append('中止原因未定义')
        if any(v.text in ('超出范围','超出表 M.11 范围','无效 BCD','无效时间','无效日期','数据异常','保留（应为 00）') for v in r.values):r.issues.append('含异常信号')
        # 整包由分片重组后直接进入这里，也必须在自己的协议通道上推进。
        protocol='附录 M' if r.name in LEGACY or r.name in ('BEM','CEM') else 'V2'
        r.snap=self.lanes[r.ch].get(protocol) or Snapshot(protocol)
        lane=advance(r)
        self.lanes[r.ch][lane.protocol]=lane
        self.states[r.ch]=r.snap=self.merge_lanes(r.ch,lane)
        self.index_values(r)

    def merge_lanes(self,ch,active):
        """界面读取当前协议的活动阶段，并用另一协议补齐尚未提供的公共状态。"""
        others=[state for name,state in self.lanes[ch].items() if name!=active.protocol]

        def latest(name):
            value=getattr(active,name)
            if value is not None:return value
            for state in reversed(others):
                value=getattr(state,name)
                if value is not None:return value
            return None

        def layers(name):
            return [getattr(state,name) for state in (active,*reversed(others))]

        switches=tuple(next((items[i] for items in layers('switches') if items[i] is not None),None) for i in range(5))
        allow=tuple(next((items[i] for items in layers('allow') if items[i] is not None),None) for i in range(2))
        return replace(active,voltage=latest('voltage'),current=latest('current'),soc=latest('soc'),
                       switches=switches,allow=allow)
    def transport(self,r,pf):
        b,ch=r.data,r.ch
        new=pf in (0x34,0x37)
        a,z=r.fid&255,(r.fid>>8)&255
        key=(ch,new,a,z)
        rev=(ch,new,z,a)
        x=b[0]
        pgn=None if new else int.from_bytes(b[5:],'little')
        if pf==0x37 and x==0:
            r.title=f'短消息应答 PGI{b[2]:02X}'
            r.summary=self.db.pgi.get(b[2],'未知 PGI')
            if b[1]!=1 or b[3:]!=b'\xff'*5 or b[2] not in next(s for s in r.msg.signals if s.name.endswith('AckPGI')).choices:
                r.issues.append('确认载荷或方向错误')
            elif (ch,b[2]) not in self.rm:r.issues.append('未见对应短消息')
            elif b[2] not in (8,9): self.rm.pop((ch,b[2]))
            return
        if pf==0x34 and x==0 or pf==0xec and x in (16,32):
            n,L=(b[1],u16(b[2:])) if new else (b[3],u16(b[1:]))
            r.title='长消息头帧' if new else ('RTS' if x==16 else 'BAM')+f' · PGN {pgn:06X}'
            r.summary=f'{n} 帧 · {L} 字节'
            if key in self.sessions:
                self.sessions.pop(key).fail('包头被替换')
                r.issues.append('替换未完成包头')
            self.finished.pop(key,None)
            if not L or (new and L<=8) or n!=(L+6)//7:
                r.issues.append('头帧长度或帧数错误')
                return
            if new and b[4:]!=b'\xff'*4:r.issues.append('头帧保留字节非 FF')
            if not new:
                d=self.db.pgn.get(pgn)
                if not d:r.issues.append('未知目标 PGN')
                elif d.sender!=r.msg.sender:r.issues.append('旧包方向错误')
                elif L>d.length or (d.name in OLD[:3] and L!=d.length) or (d.name=='BMV' and L%2):
                    r.issues.append('旧包声明长度错误')
                else:
                    if L<=8:r.issues.append('声明长度不在附录 M.3.5 多包范围，按可变长度展示')
                    self.sessions[key]=Session(r,L,n,pgn)
                return
            self.sessions[key]=Session(r,L,n)
            return
        if pf in (0x37,0xec):
            if new and x in (1,2,3) and any(v!=255 for v in b[{1:3,2:1,3:4}[x]:]):
                r.issues.append('控制帧保留位非 FF')
            r.title=({1:'LM_ACK',2:'LM_NACK',3:'LM_EndofACK'} if new else {17:'CTS 允许传输',19:'EOMA',255:'连接 ABORT'}).get(x,'未知传输控制')
            r.summary=describe(r)
            if x not in ((1,2,3) if new else (17,19,255)):
                r.issues.append('控制类型错误')
                return
            if x in (2,255):
                for k in (rev,key):
                    if k in self.sessions and self.sessions[k].pgn==pgn:
                        self.sessions.pop(k).fail('连接放弃')
                        r.issues.append('传输层放弃连接')
                        return
                # 字节已收齐也可能在结束确认前被放弃。保留日志证据，撤销待确认连接。
                for k in (rev,key):
                    pending=self.finished.get(k)
                    if pending and pending.pgn==pgn and r.time-pending.head.time<=10:
                        del self.finished[k]
                        pending.head.issues.append('整包重组后连接放弃')
                        pending.assembled.issues.append('连接已放弃，整包仅供排查')
                        r.issues.append('传输层放弃连接')
                        return
                r.issues.append('未匹配到放弃的连接')
                return
            end=x in (3,19)
            match=(self.finished if end else self.sessions).get(rev)
            if not match or match.pgn!=pgn or r.time-match.head.time>10:
                r.issues.append('未找到对应连接或目标不符')
            elif end:
                n,L=(b[1],u16(b[2:])) if new else (b[3],u16(b[1:]))
                if (n,L)!=(match.count,match.size):r.issues.append('结束确认长度或帧数不符')
                else:self.finished.pop(rev)
            else:
                start,count=(b[1],b[2]) if new else (b[2],b[1])
                if (new and not count) or (count and (start<1 or start+count-1>match.count)):
                    r.issues.append('窗口范围异常')
            return
        s=self.sessions.get(key)
        r.title=('长消息' if new else 'TP.DT')+f' · 分片 {x}'
        if not s:
            r.issues.append('无头数据或会话已结束')
            return
        r.summary=f'序号 {x} / {s.count} · 包头 #{s.head.index+1}'
        if not 1<=x<=s.count:r.issues.append('序号超范围');return
        if x in s.parts:
            if s.parts[x].data==b:r.issues.append('相同分片重复')
            else:
                r.issues.append('同序号内容冲突，丢弃整包')
                self.sessions.pop(key).fail('重传冲突')
            return
        if x!=len(s.parts)+1:r.issues.append('分片乱序')
        if new and x==1:
            d=self.db.by_id.get(b[1])
            problem=''
            if b[1] not in LM:problem='未知长消息 PGI'
            elif d.sender!=r.msg.sender:problem='长消息方向错误'
            elif d.length!=s.size:problem='长消息长度不符'
            else:
                s.limit=d.attr['LMTxLimitMs']/1000
                if r.time-s.head.time>s.limit+1e-8:problem='应用总限超时'
            if problem:
                r.issues.append(problem)
                self.sessions.pop(key).fail(problem)
                return
        if x==s.count and s.size%7 and any(v!=255 for v in b[1+s.size%7:]):
            r.issues.append('末片填充非 FF，按声明长度截取')
        s.parts[x]=r
        if len(s.parts)<s.count:return
        self.finished[key]=self.sessions.pop(key)
        parts=[s.parts[i] for i in range(1,s.count+1)]
        data=b''.join(q.data[1:] for q in parts)[:s.size]
        d=self.db.by_id[data[0]] if new else self.db.pgn[s.pgn]
        logical=Row(r.time,r.frame,r.line,data,d.frame_id,d,data[0] if new else None,'整包',d.title,
                    sources=(s.head.index,*(q.index for q in parts)),values=decode(d,data),snap=r.snap,index=len(self.rows))
        s.assembled=logical
        self.rows.append(logical)
        self.times.append(r.time)
        self.apply(logical)
