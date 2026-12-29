"""核对归档，Windows 启动冒烟。只关闭本次运行在隔离目录中的测试进程。"""
import sys,hashlib,subprocess,ctypes as ct,time,shutil,os,tempfile
from ctypes import wintypes as win
from pathlib import Path
from uuid import uuid4
from ChargeScope.dictionary import ROOT,FILE,HASH
from ChargeScope import RELEASE_VERSION
from ChargeScope.demo import packet
from ChargeScope.engine import Trace
from ChargeScope.logs import write
def archive(exe):
    from PyInstaller.archive.readers import CArchiveReader
    a=CArchiveReader(str(exe))
    names=list(a.toc)
    print('归档共',len(names),'个条目')
    for key in [FILE.name,'qwindows.dll','Qt6Widgets.dll','Qt6Core.dll','Qt6Gui.dll']:
        items=[n for n in names if n.endswith(key)]
        print(key,items)
        assert items
    assert hashlib.sha256(a.extract(FILE.name)).hexdigest().upper()==HASH
    assert not [n for n in names if n.lower().endswith(('.pdf','.blf','.asc','.csv','.log','.trc'))]
    from ChargeScope.logs import V2_FILE,V2,v2_bytes
    assert V2==V2_FILE.name and a.extract(V2)==v2_bytes(), 'MIX V2 嵌入内容与输入不一致'
    print('内嵌 MIX V2 的原始哈希一致。未见 PDF 或日志。')
def launch(command,wd,title,exe=None):
    user=ct.windll.user32
    kernel=ct.windll.kernel32
    kernel.OpenProcess.restype=win.HANDLE
    callback=ct.WINFUNCTYPE(win.BOOL,win.HWND,win.LPARAM)
    startup=subprocess.STARTUPINFO()
    startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow=0
    handle=subprocess.Popen(command,cwd=wd,startupinfo=startup)
    found={}
    @callback
    def visit(hwnd,_):
        pid=win.DWORD()
        user.GetWindowThreadProcessId(hwnd,ct.byref(pid))
        name=ct.create_unicode_buffer(512)
        user.GetWindowTextW(hwnd,name,len(name))
        if not name.value.startswith('ChargeScope'):return True
        # Windows venv 的启动器与 Qt 窗口可能分属不同进程。
        # 源码测试只匹配本次随机样例的完整标题，单文件测试核对隔离目录中的 EXE。
        if not exe and name.value!=f'ChargeScope {RELEASE_VERSION}  ·  Miki-Hunter  ·  '+title:return True
        if exe:
            proc=kernel.OpenProcess(0x1000,False,pid.value)
            if not proc:return True
            path=ct.create_unicode_buffer(1024)
            size=win.DWORD(len(path))
            ok=kernel.QueryFullProcessImageNameW(win.HANDLE(proc),0,path,ct.byref(size))
            kernel.CloseHandle(win.HANDLE(proc))
            if not ok or Path(path.value)!=exe:return True
        found[hwnd]=name.value
        return True
    start=time.monotonic()
    try:
        while handle.poll() is None and time.monotonic()-start<15:
            user.EnumWindows(visit,0)
            for h,t in found.items():
                if title in t:
                    print('子窗口',t,'耗时',round(time.monotonic()-start,2),'s',flush=True)
                    return
            time.sleep(.2)
        raise RuntimeError(('未见预期窗口',title,found,handle.poll()))
    finally:
        for hwnd in found:user.PostMessageW(hwnd,16,0,0)
        try:code=handle.wait(timeout=10)
        except subprocess.TimeoutExpired:
            handle.terminate()
            raise
        print('退出',code,flush=True)
        assert code==0

def verify(folder, binary=None, check_source=True):
    sample=folder/('中文 模拟样例 '+uuid4().hex+'.blf')
    test=Trace(packet(0,bytes.fromhex('22D00768102003F401A4015000FE')))
    write(sample,test)
    source=ROOT/'ChargeScope/app.py'
    if check_source:
        launch([sys.executable,source,sample],folder,sample.name+'  ·  离线回放  ·  3 帧 / 1 整包')
    if binary is not None:
        archive(binary)
        wd=folder/'独立启动'
        wd.mkdir()
        exe=wd/'ChargeScope.exe'
        shutil.copyfile(binary,exe)
        assert list(wd.iterdir())==[exe]
        launch([exe],wd,'模拟示例  ·  离线回放  ·  309 帧 / 3 整包',exe)
        launch([exe,sample],wd,sample.name+'  ·  离线回放  ·  3 帧 / 1 整包',exe)
        assert list(wd.iterdir())==[exe], '运行后目录包含额外文件'
        print('单文件 EXE',exe,hashlib.sha256(exe.read_bytes()).hexdigest().upper())

if __name__=='__main__':
    if not __debug__:raise SystemExit('请关闭 Python 优化选项，以免跳过归档校验。')
    with tempfile.TemporaryDirectory(prefix='cs-verify-') as folder:
        verify(Path(folder),Path(sys.argv[1]).resolve() if len(sys.argv)>1 else None,
               not os.environ.get('SKIP_SOURCE'))
