"""在空目录中生成日志、简表、信号表、Excel 和连续流程示例。"""
from pathlib import Path
from copy import deepcopy
import sys,can
from ChargeScope.engine import Trace
from ChargeScope import logs,demo
from ChargeScope.dictionary import ROOT
def main(folder):
    folder.mkdir(parents=True,exist_ok=True)
    first=demo.generate()
    trace=Trace(first)
    for ext in ('blf','asc','log','csv'):
        print('demo.'+ext,logs.write(folder/('demo.'+ext),trace))
    for name,mode in [('充电报文简表.csv',True),('充电信号明细.csv','signals'),('充电回放报告.xlsx','xlsx')]:
        print(name,logs.write(folder/name,trace,report=mode))
    another=deepcopy(first)
    for f in another:f.timestamp+=25
    frames=first+another
    for t,fid,hexdata in [(50,0x1826f456,'010100'),(50.25,0x1826f456,'010100'),(50.35,0x182756f4,'6810'),
            (51,0x1801f456,'0001000000ffffff'),(51.25,0x1801f456,'0001000000ffffff'),
            (52,0x1cec56f4,'100d0002ff000600'),(52.01,0x1ceb56f4,'01a401b80b200368'),(52.02,0x1ceb56f4,'021050f401d80eff'),
            (53,0x101956f4,'00010000'),(53.05,0x101af456,'08000000')]:
        frames.append(can.Message(arbitration_id=fid,channel=2,timestamp=t,is_extended_id=True,data=bytes.fromhex(hexdata)))
    t=Trace(frames)
    print('连续流程',logs.write(folder/'连续充电流程.blf',t),[t.rows[i].time for i in t.starts])
if __name__=='__main__':main(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'output'/'samples')
