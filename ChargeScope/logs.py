"""文件适配器。只写物理帧，报告单独处理。"""
from pathlib import Path
from copy import copy
from functools import lru_cache
import csv,math,os,re,tempfile
import can
from .engine import ident
READ={'.blf':can.BLFReader,'.asc':can.ASCReader,'.log':can.CanutilsLogReader,'.trc':can.TRCReader}
WRITE={'.blf':can.BLFWriter,'.asc':can.ASCWriter,'.log':can.CanutilsLogWriter}
HEADER='时间戳(s),通道,ID,方向,扩展帧,DLC,数据,FD,BRS,ESI,RTR,Error'
from .reports import (REPORT,SIGNALS,LEGACY_REPORT,LEGACY_SIGNALS,PREVIOUS_REPORT,PREVIOUS_SIGNALS,
                      compact,fields,workbook)
from .dictionary import FILE,HASH,MIX
import hashlib
# 解码、原样导出和单文件打包共用同一份 MIX V2，保留输入字节。
V2=MIX
V2_FILE=FILE

def v2_bytes():
    blob=V2_FILE.read_bytes()
    if hashlib.sha256(blob).hexdigest().upper()!=HASH:
        raise ValueError(f'MIX V2 文件指纹不符，已停止操作。{V2_FILE}')
    return blob

OLD_REPORT='相对时间,通道,CAN ID,名称,中文说明,类型,数据,状态,阶段,解析,信号与物理值'
def normalize(s):
    return re.sub(r'[\s_\-()（）\[\]]','',s).lower()
def boolean(s,default=False):
    s=s.strip().casefold()
    if not s:return default
    if s in ('1','是','true','yes','扩展','扩展帧','extended','ext','fd','on','rtr','error'):return True
    if s in ('0','否','false','no','标准','标准帧','standard','std','off'):return False
    raise ValueError('未知标志 '+s)
def parse_channel(s):
    if s.isdigit():
        if int(s)<1: raise ValueError('数字通道应从 1 开始，设备名请用 can0')
        return int(s)-1
    if re.fullmatch(r'can\d+',s,re.I):return int(s[3:])
    return s or None
def parse_stamp(s,ms):
    if ':' in s:
        h,m,x=s.split(':')
        v=int(h)*3600+int(m)*60+float(x)
    else:v=float(s)/(1000 if ms else 1)
    if not math.isfinite(v):raise ValueError('时间必须是有限值')
    return v
def csv_encoding(path):
    with path.open('rb') as source:
        prefix=source.read(3)
    if prefix.startswith((b'\xff\xfe',b'\xfe\xff')):return 'utf-16'
    if prefix==b'\xef\xbb\xbf':return 'utf-8-sig'
    # 无 BOM 文件的中文可能仅出现在末行。分块探测，避免保留整份字节和文本副本。
    try:
        with path.open(encoding='utf-8') as source:
            while source.read(1024*1024):pass
    except UnicodeDecodeError:
        return 'gb18030'
    return 'utf-8'

def parse_csv(path):
    with path.open(encoding=csv_encoding(path),newline='') as stream:
        yield from csv_frames(stream)

def csv_frames(stream):
    first=stream.readline().strip()
    if not first:raise ValueError('CSV 文件为空或缺少表头')
    stream.seek(0)
    if first=='timestamp,arbitration_id,extended,remote,error,dlc,data':
        with can.CSVReader(stream) as reader:
            yield from reader
        return
    reports=(REPORT,SIGNALS,PREVIOUS_REPORT,PREVIOUS_SIGNALS,LEGACY_REPORT,LEGACY_SIGNALS,OLD_REPORT)
    if first in reports:raise ValueError('中文解析报告不能当作原始日志导入')
    delimiter=max(',;\t',key=first.count)
    rows=csv.reader(stream,delimiter=delimiter,strict=True)
    fields=[normalize(s) for s in next(rows)]
    @lru_cache(maxsize=None)
    def col(*options):return next((k for k in options if k in fields),None)
    time=col('时间戳s','时间s','时间戳ms','时间ms','时间戳','时间','相对时间','相对时间s','相对时间ms',
             'timestamps','timestamp','timestampms','times','time','timems','relativetime','时:分:秒','hh:mm:ss','时间戳秒','时间秒')
    fid=col('id','canid','报文id','帧id','标识符','arbitrationid','can标识符')
    data=col('数据','data','payload','数据hex','datahex','报文数据','数据域','hex')
    split=col('d0','byte0','字节0')
    if not time or not fid or not (data or split):raise ValueError('CSV 缺列，需要时间、ID、数据或 D0…')
    byte_keys=[split[:-1]+str(j) for j in range(64)] if split else []
    def get(*opts):return obj.get(col(*opts),'')
    for row in rows:
        if not any(s.strip() for s in row):continue
        try:
            obj=dict(zip(fields,(s.strip() for s in row)))
            ts=parse_stamp(obj[time],time.endswith('ms'))
            rawid=obj[fid].lower()
            cleaned=rawid.removesuffix('h').removesuffix('x').removeprefix('0x')
            if not re.fullmatch('[0-9a-f]{1,8}',cleaned):raise ValueError('非法十六进制 ID')
            i=int(cleaned,16)
            ide=boolean(get('扩展帧','扩展','ide','extended','isextendedid','帧格式','帧类型'),i>2047 or rawid.endswith('x') or len(cleaned)==8)
            ch=parse_channel(get('通道','通道号','channel','bus','ch'))
            direction=get('方向','dir','direction','rxtx','收发').lower()
            if direction not in ('rx','tx','接收','发送','收','发','r','t',''):raise ValueError('方向无效')
            tx=direction in ('tx','发送','发','t')
            remote=boolean(get('rtr','remote','远程帧','isremoteframe'))
            if data:
                raw=re.sub(r'0[xX]|[\s,:-]','',obj[data])
                if not re.fullmatch('(?:[0-9a-fA-F]{2})*',raw):raise ValueError('数据含非法 HEX 或半字节')
                buf=bytes.fromhex(raw)
            else:
                parts=[obj.get(key,'') for key in byte_keys]
                while parts and not parts[-1]:parts.pop()
                if not all(re.fullmatch(r'(0[xX])?[a-fA-F0-9]{1,2}',s) for s in parts):raise ValueError('分列字节缺失或非法 HEX')
                buf=bytes(int(s,16) for s in parts)
            dlc=int(get('dlc','长度','len','length','数据长度') or len(buf))
            fd=boolean(get('fd','isfd','canfd'),dlc>8)
            if dlc<0 or dlc>(64 if fd else 8) or not remote and dlc>len(buf):raise ValueError('DLC 与数据长度不符')
            yield can.Message(timestamp=ts,channel=ch,arbitration_id=i,is_rx=not tx,is_extended_id=ide,
                is_fd=fd,bitrate_switch=boolean(get('brs','bitrateswitch')),error_state_indicator=boolean(get('esi','errorstateindicator')),
                is_error_frame=boolean(get('error','错误帧','iserrorframe')),is_remote_frame=remote,
                dlc=dlc,data=b'' if remote else buf[:dlc],check=True)
        except (ValueError,KeyError,OverflowError) as e:
            raise ValueError(f'CSV 第 {rows.line_num} 行格式错误，{e}') from e
def read(path):
    path=Path(path)
    ext=path.suffix.lower()
    frames=[]
    try:
        if ext=='.csv':frames.extend(parse_csv(path))
        elif ext in READ:
            with READ[ext](path,**({'relative_timestamp':False} if ext=='.asc' else {})) as reader:
                for f in reader:
                    if ext=='.log' and isinstance(f.channel,str) and re.fullmatch('can[0-9]+',f.channel):
                        f.channel=int(f.channel[3:])
                    if ext=='.trc' and isinstance(f.channel,int) and f.channel>0:f.channel-=1
                    frames.append(f)
        else:raise ValueError('仅支持 BLF、ASC、CSV、candump LOG、TRC')
        if not frames:raise ValueError('文件为空或没有可识别的帧')
        return frames
    except Exception as e:raise ValueError(f'读取 {path.name} 失败，已读 {len(frames)} 帧。{e}') from e

def write(path,trace,indices=None,report=False):
    path=Path(path)
    ext=path.suffix.lower()
    if path.exists():raise FileExistsError('目标已存在，已保留原文件。请换用新文件名。')
    is_dbc=report=='dbc'
    if is_dbc and ext!='.dbc':raise ValueError('请使用 .dbc 扩展名')
    if report=='xlsx' and ext!='.xlsx':raise ValueError('请使用 .xlsx 扩展名')
    if report in (True,'signals') and ext!='.csv':raise ValueError('请使用 .csv 扩展名')
    if not report and ext not in (*WRITE,'.csv'):raise ValueError('TRC 只读')
    if not is_dbc and indices is not None and not len(indices):raise ValueError('没有可导出的记录')
    items=[V2] if is_dbc else ([trace.rows[j] for j in indices] if indices is not None else trace.rows) if report else trace.select(indices)
    count=len(items)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,suffix=ext) as tmp:
        dest=Path(tmp.name)
    try:
        if is_dbc:
            dest.write_bytes(v2_bytes())
        elif report=='xlsx':
            workbook(dest,items)
        elif ext=='.csv':
            with dest.open('w',encoding='utf-8-sig',newline='') as stream:
                out=csv.writer(stream)
                out.writerow((SIGNALS if report=='signals' else REPORT if report else HEADER).split(','))
                if report:
                    count=0
                    for r in items:
                        for row in (fields(r) if report=='signals' else [compact(r)]):
                            row[1]=f'{r.time:.9f}'.rstrip('0').rstrip('.') or '0'
                            out.writerow([("'"+x if isinstance(x,str) and x.startswith(('=','+','-','@','\t','\r')) else x) for x in row])
                            count+=1
                else:
                    for f in items:
                        c=f.channel+1 if isinstance(f.channel,int) else f.channel
                        out.writerow([f'{f.timestamp:.9f}',c,ident(f.arbitration_id),'Rx' if f.is_rx else 'Tx',
                            int(f.is_extended_id),f.dlc,f.data.hex(' ').upper(),*map(int,(f.is_fd,f.bitrate_switch,
                            f.error_state_indicator,f.is_remote_frame,f.is_error_frame))])
        else:
            shift=946684800-trace.origin if ext in ('.blf','.asc') and trace.origin<315532800 else 0
            with WRITE[ext](dest) as writer:
                for f in items:
                    msg=copy(f)
                    msg.timestamp+=shift
                    writer(msg)
        if os.name=='nt':os.rename(dest,path)
        else:os.link(dest,path)
    finally:dest.unlink(missing_ok=True)
    return count
