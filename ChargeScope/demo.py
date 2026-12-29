"""完全确定的物理帧，不产生虚拟整包或应答。"""
import sys, math, struct
from pathlib import Path
if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from ChargeScope.dictionary import CARRIER, database
from can import Message

def packet(t,data,channel=2):
    d=database().by_id[data[0]]
    fid=0x1834F456 if d.sender=='SECC' else 0x183456F4
    n=(len(data)+6)//7
    for j in range(n+1):
        buf=struct.pack('<BBH',0,n,len(data)) if not j else bytes([j])+data[7*(j-1):7*j]
        yield Message(timestamp=t+.01*j,channel=channel,arbitration_id=fid,data=buf.ljust(8,b'\xff'),is_extended_id=True,check=True)

def generate(channel=2):
    frames=[]
    def send(t,fid,data):
        frames.append(Message(timestamp=t,channel=channel,arbitration_id=fid,is_extended_id=True,data=data,check=True))
    def sm(t,pgi,body):
        send(t,CARRIER[pgi],(bytes([pgi])+body).ljust(8,b'\xff'))
    def batch(*events):
        for t,h in events:
            data=bytes.fromhex(h)
            if data[0] in CARRIER:sm(t,data[0],data[1:])
            else:frames.extend(packet(t,data,channel))
    send(0,0x0c38f456,bytes.fromhex('00 00 02 00 00 02 01 FF'))
    send(.1,0x0c3956f4,bytes.fromhex('00 01 02 00 00 02 01 FF'))
    data=bytearray(57)
    data[0]=17
    for i in (1,2,11,25,41,49): data[i]=1
    frames.extend(packet(.8,data,channel))
    batch((1.1,'12 01 00 00 01 00 01 01'),(1.5,'01 20 01'),(1.7,'02 AA'),
          (2,'21 20 1C D0 07 D0 07 0A 00 FE'),(2.25,'22 D0 07 68 10 20 03 F4 01 A4 01 50 00 FE'),
          (2.5,'07 AA'),(2.6,'51 02 02 02 02'),(3.5,'71 AA'),(3.65,'72 AA B0 0E'),(3.7,'05 AA AA'),(3.8,'06 AA AA'))
    for i in range(121):
        t=4+i*.125
        v=3760+3*i+round(18*math.sin(i/8))
        a=round(min(1500,80*i,max(0,120-i)*50)+10*(1+math.sin(i/3)))
        if i in (48,56):sm(t-.01,0x79,bytes([170 if i==48 else 0]))
        if 48<=i<56:a=0
        sm(t,0x73,struct.pack('<HHB',4200,a,2))
        sm(t+.025,0x76,struct.pack('<HH',v,max(0,a-5)))
        if i%4==0:sm(t+.05,0x74,struct.pack('<HH',500+3*i,34-i//4))
    batch((19.25,'04 01 01 01 00'),(19.4,'03 01 03 02 FF'),(19.6,'05 00 00'),(19.7,'06 00 00'),(20.1,'91 03'))
    sm(20.4,0x93,struct.pack('<HH',290,0))
    sm(20.6,0x94,struct.pack('<H',860))
    return frames
if __name__=='__main__':
    from ChargeScope.logs import write
    from ChargeScope.engine import Trace
    out=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent.parent/'output'/'demo.csv'
    write(out,Trace(generate()))
    print(out)
