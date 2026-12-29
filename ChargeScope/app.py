"""ChargeScope 原生桌面入口。"""
import sys,time
from pathlib import Path
if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from PySide6.QtCore import (Qt,QAbstractTableModel,QModelIndex,QTimer,QThread,Signal,
    QEvent,QSize,QPoint,QEasingCurve,QPropertyAnimation,QSignalBlocker,Slot)
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,
    QPushButton,QComboBox,QLineEdit,QFileDialog,QTableView,QAbstractItemView,QSplitter,
    QTextBrowser,QCheckBox,QMenu,QFrame,QScrollArea,QGraphicsOpacityEffect,QSizePolicy)
from PySide6.QtGui import QColor,QKeySequence,QShortcut,QTextOption
from ChargeScope.engine import Trace,Snapshot,FILTERS,channel,ident
from ChargeScope.visuals import Flow,Curves,Timeline,icon,font,standard_name,INK,DIM,RED,GREEN
from ChargeScope import AUTHOR,PROJECT,REPOSITORY,RELEASE_VERSION,__version__,demo,logs
from bisect import bisect_right,bisect_left

STYLE="""
QMainWindow, QWidget#base { background:#f3f5f8; }
QWidget {color:#202735;}
QFrame#card {background:white; border:1px solid #e6ebf0; border-radius:14px;}
QLabel#sub {color:#697589;}
QPushButton,QLineEdit,QComboBox {background:white; border:1px solid #dfe6ee;border-radius:9px;padding:5px 11px;min-height:20px;}
QComboBox {padding-right:20px;}
QComboBox::drop-down {border:none;width:20px;} QComboBox::down-arrow {image:none;}
QComboBox QAbstractItemView,QMenu {background:white;border:1px solid #e1e6ef;selection-background-color:#dfedff;selection-color:#202735;padding:5px;}
QMenu::item {padding:7px 18px;border-radius:5px;}
QMenu::item:selected {background:#e4f0ff;}
QPushButton:hover,QComboBox:hover {background:#f2f7ff;border-color:#accfff;}
QPushButton:pressed {background:#daeaff;}
QPushButton#primary,QPushButton#play {background:#0576ef;border:0;color:white;}
QPushButton#primary:hover,QPushButton#play:hover {background:#1686ff;}
QPushButton#primary:pressed,QPushButton#play:pressed {background:#035ac8;}
QPushButton#play {border-radius:18px;padding:0;min-height:36px;max-height:36px;}
QPushButton#plain {background:transparent;border:none;padding:3px;}
QPushButton#plain:hover {background:#edf3fb;}
QPushButton#alert {color:#bc3848;background:#fff5f4;border:1px solid #f7dcdf;}
QPushButton#alert:hover {background:#ffe8e8;}
QPushButton:disabled,QLineEdit:disabled,QComboBox:disabled {color:#a4acb8;background:#eff2f6;}
QLineEdit:focus,QComboBox:focus {border:1px solid #0576ef;}
QTableView {background:white;alternate-background-color:#f8fafc;selection-background-color:#dfedff;selection-color:#123965;border:none;outline:none;}
QTableView::item {padding:0 5px;border:0;}
QTableView::item:hover:!selected {background:#eff6ff;}
QHeaderView::section {background:#f1f4f8;color:#536378;border:0;padding:5px 5px;font-size:12px;}
QTextBrowser {background:white;border:0;selection-background-color:#c5dfff;}
QSplitter::handle {background:transparent;}
QSplitter::handle:hover {background:#c7dff8;border-radius:4px;}
QScrollBar {background:transparent;width:9px;height:9px;}
QScrollBar::handle {border-radius:4px;background:#cbd4e1;min-height:27px;min-width:27px;}
QScrollBar::handle:hover {background:#9baabf;}
QScrollBar::add-line,QScrollBar::sub-line {width:0;height:0;}
QScrollBar::add-page,QScrollBar::sub-page {background:transparent;}
QSlider::groove:horizontal {height:5px;background:#e3eaf2;border-radius:2px;}
QSlider::sub-page:horizontal {background:#0576ef;border-radius:2px;}
QSlider::handle:horizontal {background:white;border:3px solid #0576ef;width:10px;margin:-6px 0;border-radius:8px;}
QCheckBox {spacing:6px;}
QToolTip {background:white;color:#334053;padding:6px;border:1px solid #ccd6e1;}
QLabel#credit {color:#51647b;padding:0 4px 0 0;}
"""
def card():
    obj=QFrame();obj.setObjectName('card')
    return obj
def layout(parent,vertical=False,pad=(0,0,0,0),space=9):
    box=(QVBoxLayout if vertical else QHBoxLayout)(parent)
    box.setContentsMargins(*pad);box.setSpacing(space)
    return box
def button(caption,shape='',name='',tip=''):
    b=QPushButton(caption)
    b.setObjectName(name);b.setCursor(Qt.CursorShape.PointingHandCursor)
    if shape:b.setIcon(icon(shape,'white' if name in ('primary','play') else RED if name=='alert' else INK))
    b.setIconSize(QSize(18,18));b.setToolTip(tip)
    return b
class Choice(QComboBox):
    def paintEvent(self,e):
        super().paintEvent(e)
        from PySide6.QtGui import QPainter
        p=QPainter(self)
        icon('down',DIM).paint(p,self.width()-21,(self.height()-16)//2,16,16)
        p.end()
def combo(values):
    c=Choice();c.addItems(values);c.setCursor(Qt.CursorShape.PointingHandCursor);return c
def sub(text):
    l=QLabel(text);l.setObjectName('sub');return l
class Model(QAbstractTableModel):
    columns=('时间 / s','通道','方向','CAN ID','报文','中文名称','长度','数据 / HEX','解析结果')
    def __init__(self):
        super().__init__()
        self.trace=None
        self.ids=[]
        self.mono=font(13,False,'Consolas')
    def change(self,trace,ids):
        self.beginResetModel();self.trace=trace;self.ids=ids;self.endResetModel()
    def rowCount(self,parent=QModelIndex()):return 0 if parent.isValid() else len(self.ids)
    def columnCount(self,parent=QModelIndex()):return 9
    def headerData(self,section,orientation,role):
        if orientation==Qt.Orientation.Horizontal and role==Qt.ItemDataRole.DisplayRole:return self.columns[section]
    def data(self,idx,role):
        if not idx.isValid():return
        r=self.trace.rows[self.ids[idx.row()]]
        j=idx.column()
        if role==Qt.ItemDataRole.DisplayRole:
            if j==0:return f'{r.time:.6f}'
            if j==1:return channel(r.ch)
            if j==2:return r.direction
            if j==3:return ident(r.fid)
            if j==4:return r.name
            if j==6:return str(len(r.data) if r.sources else r.frame.dlc)
            if j==7:return r.hex
            if j==8:return (r.status+'  ' if r.issues else '')+r.summary
            flag='! ' if r.issues else '■ ' if r.stop else '◆ ' if r.sources else ''
            return flag+r.label
        if role==Qt.ItemDataRole.ForegroundRole:
            if r.stop or r.issues:return QColor('#bc3344')
            if r.sources:return QColor('#0063c4')
            if j==2:return QColor(GREEN if r.direction=='Rx' else '#aa5e11')
        if role==Qt.ItemDataRole.FontRole and j in (0,3,7):return self.mono
        if role==Qt.ItemDataRole.ToolTipRole:return r.label+'\n'+r.hex+'\n'+r.status+'  '+r.summary
        if role==Qt.ItemDataRole.TextAlignmentRole and j in (1,2,6):return Qt.AlignmentFlag.AlignCenter

class Task(QThread):
    result=Signal(object)
    failure=Signal(str)
    def __init__(self,fn,parent):
        super().__init__(parent);self.fn=fn
    def run(self):
        try:self.result.emit(self.fn())
        except Exception as e:self.failure.emit(str(e))

class Window(QMainWindow):
    def __init__(self,path=None):
        super().__init__()
        self.resize(min(1520,max(1040,self.screen().availableGeometry().width()-30)),
                    min(960,max(710,self.screen().availableGeometry().height()-46)))
        self.setMinimumSize(1040,710)
        self.setWindowIcon(icon('logo'));self.setWindowTitle(f'{PROJECT} {RELEASE_VERSION}  ·  {AUTHOR}  ·  离线充电通信回放')
        self.setAcceptDrops(True)
        self.trace=None;self.cur=-1;self.pos=0;self.bound=object();self.job=None;self.last_error=''
        self.shown=None;self.pending_export=None;self.path=None;self.auto=True
        self.model=Model()
        self.timer=QTimer(self);self.timer.setInterval(20);self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.debounce=QTimer(self);self.debounce.setSingleShot(True);self.debounce.setInterval(170)
        self.debounce.timeout.connect(self.filter)
        self.base=QWidget();self.base.setObjectName('base');self.setCentralWidget(self.base)
        outer=layout(self.base,True,(16,9,16,14),8)
        bar=QHBoxLayout();outer.addLayout(bar);bar.setSpacing(10)
        logo=QLabel();logo.setPixmap(icon('logo').pixmap(36,36));bar.addWidget(logo)
        brand=QLabel(PROJECT);brand.setFont(font(23,True,'Segoe UI'));bar.addWidget(brand)
        credit=QLabel(f'作者 <a href="{REPOSITORY}" style="color:#245589;text-decoration:none">{AUTHOR}</a> · {RELEASE_VERSION}')
        credit.setObjectName('credit');credit.setTextFormat(Qt.TextFormat.RichText);credit.setOpenExternalLinks(True)
        credit.setToolTip('项目归属：'+REPOSITORY);bar.addWidget(credit)
        self.source=sub('加载中…');self.source.setMinimumWidth(90);self.source.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        bar.addSpacing(8);bar.addWidget(self.source,1)
        self.sample=button(' 示例','demo');self.sample.clicked.connect(lambda:self.load(None))
        self.openBtn=button(' 打开日志','folder','primary','Ctrl+O');self.openBtn.clicked.connect(self.open_dialog)
        self.saveBtn=button(' 导出','save')
        menu=QMenu(self.saveBtn)
        for j,name in enumerate(['全部原始帧     Ctrl+E','当前筛选的原始帧','精简报告  ·  CSV','信号明细  ·  CSV','分表报告  ·  Excel','导出 DBC  ·  MIX V2']):
            if j in (2,5):menu.addSeparator()
            menu.addAction(name,lambda j=j:self.export_dialog(j))
        self.saveBtn.setMenu(menu)
        for b in (self.sample,self.openBtn,self.saveBtn):b.setFixedHeight(35);bar.addWidget(b)
        bar.setContentsMargins(4,4,4,4)
        top=card();top.setFixedHeight(144);outer.addWidget(top)
        self.flow=Flow();layout(top,pad=(1,1,1,1)).addWidget(self.flow)
        self.flow.jump.connect(self.jump_stage)
        player=card();player.setFixedHeight(54);outer.addWidget(player)
        row=layout(player,pad=(13,7,13,7),space=9)
        prev=button('','prev','plain','上一帧   Ctrl+←');prev.clicked.connect(lambda:self.step(-1))
        self.play=button('','play','play','播放 / 暂停   Space')
        self.play.setFixedSize(36,36);self.play.setIconSize(QSize(24,24));self.play.clicked.connect(self.toggle)
        nxt=button('','next','plain','下一帧   Ctrl+→');nxt.clicked.connect(lambda:self.step(1))
        self.rate=combo([f'{s}×' for s in (0.1,0.25,0.5,1,2,5,10,50)]);self.rate.setCurrentIndex(3)
        self.clock=QLabel();self.clock.setFont(font(14,True,'Consolas'));self.clock.setMinimumWidth(157)
        self.timeline=Timeline(Qt.Orientation.Horizontal)
        self.timeline.setRange(0,1000000);self.timeline.setCursor(Qt.CursorShape.PointingHandCursor)
        self.timeline.sliderPressed.connect(self.pause)
        self.timeline.valueChanged.connect(self.slide)
        self.follow=QCheckBox('跟随滚动');self.follow.setChecked(True)
        self.follow.clicked.connect(lambda on:self.sync() if on else None)
        self.manage=button('曲线 · 3','','','全库模糊搜索，选择 1 至 20 条曲线')
        self.manage.clicked.connect(self.configure_curves)
        self.nextstart=button('下一开始','next','','跳到下一段充电流程的起点')
        self.nextstart.clicked.connect(self.next_start)
        self.nextstop=button(' 下一中止','stop','alert');self.nextstop.clicked.connect(self.next_stop)
        for b in (prev,self.play,nxt,self.rate,self.clock,self.timeline,self.manage,self.follow,self.nextstart,self.nextstop):row.addWidget(b)
        self.vert=QSplitter(Qt.Orientation.Vertical);outer.addWidget(self.vert,1)
        chart=card();self.vert.addWidget(chart)
        self.curves=Curves()
        self.curves.configure.connect(self.configure_curves)
        self.scroller=QScrollArea()
        self.scroller.setWidgetResizable(True)
        self.scroller.setWidget(self.curves)
        self.scroller.setStyleSheet('QScrollArea {border:none;background:white} QScrollArea > QWidget > QWidget {background:white;}')
        self.scroller.setMinimumHeight(145)
        self.scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout(chart,pad=(7,4,7,4)).addWidget(self.scroller)
        self.curves.seek.connect(self.seek)
        self.horiz=QSplitter(Qt.Orientation.Horizontal);self.vert.addWidget(self.horiz)
        for sp in (self.vert,self.horiz):sp.setChildrenCollapsible(False);sp.setHandleWidth(9)
        pane=card();self.horiz.addWidget(pane)
        panel=layout(pane,True,(8,9,8,6),7)
        tools=QHBoxLayout();tools.setSpacing(7);panel.addLayout(tools)
        self.search=QLineEdit();self.search.setClearButtonEnabled(True);self.search.setPlaceholderText('搜索 ID、PGI、报文、中文、HEX')
        self.search.addAction(icon('search',DIM),QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(lambda _:self.debounce.start())
        self.channels=combo([]);self.channels.currentIndexChanged.connect(self.filter)
        self.types=combo(FILTERS);self.types.currentIndexChanged.connect(self.filter)
        self.other=QCheckBox('其他报文');self.other.setToolTip('包含 MIX V2 数据库未定义的其他帧；切换后会重新解析当前文件，导出也同步包含')
        self.other.toggled.connect(self.toggle_other)
        self.count=sub('');reset=button('重置','reset','plain');reset.clicked.connect(self.reset)
        tools.addWidget(self.search,1)
        for obj in (self.channels,self.types,self.other,self.count,reset):tools.addWidget(obj)
        self.table=QTableView();panel.addWidget(self.table)
        v=self.table;v.setModel(self.model);v.setAlternatingRowColors(True);v.setShowGrid(False)
        v.setWordWrap(False);v.verticalHeader().hide();v.verticalHeader().setDefaultSectionSize(29)
        v.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        v.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        v.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        v.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        v.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        v.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        v.horizontalHeader().setStretchLastSection(True)
        for j,width in enumerate((88,62,46,86,126,198,47,200,240)):v.setColumnWidth(j,width)
        v.clicked.connect(self.clicked);v.doubleClicked.connect(self.copy_details)
        v.selectionModel().currentRowChanged.connect(self.selected)
        v.viewport().installEventFilter(self);v.verticalScrollBar().sliderPressed.connect(lambda:self.follow.setChecked(False))
        details=card();details.setMinimumWidth(255);self.horiz.addWidget(details)
        right=layout(details,True,(12,8,10,7),3)
        caption=QHBoxLayout();right.addLayout(caption)
        h=QLabel('报文详情');h.setFont(font(15,True));caption.addWidget(h)
        self.badge=sub('');caption.addStretch();caption.addWidget(self.badge)
        cp=button('复制','','plain');cp.clicked.connect(self.copy_details);caption.addWidget(cp)
        self.detail=QTextBrowser();self.detail.setOpenLinks(False);self.detail.setWordWrapMode(QTextOption.WrapMode.WrapAnywhere)
        self.detail.anchorClicked.connect(self.link);right.addWidget(self.detail)
        self.vert.setSizes([225,415]);self.horiz.setSizes([1040,370])
        self.toast=QLabel(self);self.toast.setStyleSheet('background:#202b3d;color:white;padding:10px 19px;border-radius:17px;')
        self.toast.setWordWrap(True);self.toast.setMaximumWidth(710)
        effect=QGraphicsOpacityEffect(self.toast);self.toast.setGraphicsEffect(effect)
        self.fade=QPropertyAnimation(effect,b'opacity',self);self.fade.finished.connect(self.toast.hide)
        self.toast_slide=QPropertyAnimation(self.toast,b'pos',self);self.toast_slide.setDuration(220)
        self.toast_slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toast.hide()
        for seq,fn in [('Ctrl+O',self.open_dialog),('Ctrl+E',lambda:self.export_dialog(0)),('Ctrl+F',self.find),
                       ('Ctrl+Left',lambda:self.step(-1)),('Ctrl+Right',lambda:self.step(1)),('Space',self.toggle)]:
            QShortcut(QKeySequence(seq),self,activated=fn)
        self.load(path)

    def find(self):
        self.search.setFocus();self.search.selectAll()
    def notify(self,text,error=False):
        self.fade.stop();self.toast.setTextFormat(Qt.TextFormat.PlainText);self.toast.setText(text)
        self.toast.adjustSize()
        target=QPoint((self.width()-self.toast.width())//2,self.height()-self.toast.height()-32)
        self.toast_slide.stop();self.toast_slide.setStartValue(QPoint(target.x(),target.y()+12));self.toast_slide.setEndValue(target)
        self.toast.move(target.x(),target.y()+12)
        self.toast.show();self.toast.raise_()
        self.toast_slide.start()
        self.fade.setDuration(8500 if error else 2200)
        for t,v in [(0,0),(.07,1),(.86,1),(1,0)]:self.fade.setKeyValueAt(t,v)
        self.fade.start()
    def run_task(self,fn,callback,msg):
        if self.job:return
        self.pause();self.last_error=''
        self.base.setEnabled(False)
        self.source.setText(msg)
        self.debounce.stop()
        task=Task(fn,self);self.job=task
        task.result.connect(callback)
        task.failure.connect(self.failure)
        task.finished.connect(self.finish)
        task.start()
    @Slot(str)
    def failure(self,msg):
        self.last_error=msg
        self.notify(msg,True)
    @Slot()
    def finish(self):
        self.job.deleteLater();self.job=None
        self.base.setEnabled(True)
        self.saveBtn.setEnabled(bool(self.trace))
        title=self.path.name if self.path else '模拟示例 · 非实车检测'
        excluded=f'   ·   已排除其他帧 {self.trace.excluded_count:,}' if self.trace and self.trace.excluded_count else ''
        self.source.setText((title if self.trace else '未载入日志')+'   /   离线回放 · 阶段推断'+excluded)
        self.source.setToolTip(str(self.path or '确定性模拟数据')+' · 阶段为推断，不能用于一致性判定')
        if self.trace:self.source.setToolTip(self.source.toolTip()+' · '+self.trace.db.backend)
        if self.pending_export is not None:
            request,self.pending_export=self.pending_export,None
            if not self.last_error:self.export(*request)
    def load(self,path):
        if self.job:return
        self.request=Path(path) if path else None
        include=self.other.isChecked()
        self.run_task(lambda:Trace(logs.read(path) if path else demo.generate(),include_other=include),self.install,'正在读取和解析…')
    def toggle_other(self,checked):
        if not self.job:self.load(self.path if self.path else None)
    @Slot(object)
    def install(self,trace):
        self.path=self.request;self.trace=trace;self.cur=-1;self.bound=object();self.shown=None
        self.setWindowTitle(f'{PROJECT} {RELEASE_VERSION}  ·  {AUTHOR}  ·  '+(self.path.name if self.path else '模拟示例')+f'  ·  离线回放  ·  {trace.count} 帧 / {len(trace.rows)-trace.count} 整包')
        with QSignalBlocker(self.channels):
            self.channels.clear();self.channels.addItem('全部通道')
            for c in trace.states:self.channels.addItem(channel(c),c)
        self.follow.setChecked(True)
        self.reset()
        self.locate(0 if self.path else trace.at(8.525))
        if self.path:
            skipped=f'，已排除其他帧 {trace.excluded_count:,} 个' if trace.excluded_count else ''
            self.notify(f'已读入 {trace.count:,} 帧，重组 {len(trace.rows)-trace.count:,} 包{skipped}')
    def open_dialog(self):
        if self.job:return
        self.pause()
        path,_=QFileDialog.getOpenFileName(self,'打开离线日志','','CAN 日志 (*.blf *.asc *.csv *.log *.trc);;全部文件 (*)')
        if path:self.load(path)
    def export_dialog(self,mode):
        if not self.trace or self.job:return
        self.pause()
        kinds={2:'CSV (*.csv)',3:'CSV (*.csv)',4:'Excel (*.xlsx)',5:'CAN 数据库 (*.dbc)'}.get(mode,'BLF (*.blf);;ASC (*.asc);;CSV (*.csv);;candump (*.log)')
        initial={2:f'{PROJECT}_充电报文简表.csv',3:f'{PROJECT}_充电信号明细.csv',4:f'{PROJECT}_充电回放报告.xlsx',5:logs.V2}.get(mode,'')
        path,kind=QFileDialog.getSaveFileName(self,'另存为新文件',initial,kinds,options=QFileDialog.Option.DontConfirmOverwrite)
        if path:
            if not Path(path).suffix:path+=kind.split('*')[1][:-1]
            self.export(path,mode)
    def export(self,path,mode):
        if self.job or not self.trace:return
        # 输入关键词后立即导出时，等待当前筛选完成，避免写入上次结果。
        if self.debounce.isActive():
            self.filter()
            if self.job:
                self.pending_export=(path,mode)
                return
        ids=tuple(self.model.ids) if mode and mode!=5 else None
        self.mode=mode
        fmt={2:True,3:'signals',4:'xlsx',5:'dbc'}.get(mode,False)
        self.run_task(lambda:logs.write(path,self.trace,ids,fmt),self.saved,'正在导出…')
    @Slot(object)
    def saved(self,n):self.notify('已原样导出 MIX V2 数据库' if self.mode==5 else f'已导出 {n:,} 条记录')
    def dragEnterEvent(self,e):
        if not self.job and e.mimeData().hasUrls() and e.mimeData().urls()[0].isLocalFile():
            e.acceptProposedAction();self.notify('松开以打开日志')
    def dropEvent(self,e):
        if not self.job and e.mimeData().hasUrls() and e.mimeData().urls()[0].isLocalFile():
            self.load(e.mimeData().urls()[0].toLocalFile());e.acceptProposedAction()
    def closeEvent(self,e):
        if self.job:e.ignore();self.notify('任务进行中，请稍后关闭')
        else:self.pause();e.accept()
    def eventFilter(self,obj,e):
        if e.type()==QEvent.Type.Wheel and obj==self.table.viewport():self.follow.setChecked(False)
        return super().eventFilter(obj,e)

    def reset(self):
        for obj in (self.channels,self.types,self.search):
            with QSignalBlocker(obj):
                if obj==self.search:obj.clear()
                else:obj.setCurrentIndex(0)
        self.debounce.stop();self.filter()
    def filter(self,*args):
        if not self.trace:return
        self.debounce.stop()
        ch=self.channels.currentData()
        words=self.search.text().split()
        k=self.types.currentIndex()
        single=bool(self.channels.currentIndex())
        trace=self.trace
        def collect():
            channels=[r.index for r in trace.rows if not single or r.ch==ch]
            times=[trace.times[i] for i in channels]
            ids=[i for i in channels if trace.rows[i].matches(k,None,words)] if k or words else channels
            return channels,times,ids
        if len(trace.rows)>15000 and not self.job:
            self.run_task(collect,self.filtered,'正在筛选…')
        else:self.filtered(collect())
    @Slot(object)
    def filtered(self,result):
        self.channel_ids,self.channel_times,ids=result
        self.auto=True;self.model.change(self.trace,ids);self.auto=False
        self.count.setText(f'{len(ids):,} / {len(self.trace.rows):,}')
        if self.cur>=0:
            j=bisect_left(ids,self.cur)
            if ids and (j==len(ids) or ids[j]!=self.cur) and not self.timer.isActive():self.locate(ids[0])
            elif not self.channels.currentIndex() or self.trace.rows[self.cur].ch==self.channels.currentData():
                self.locate(self.cur,self.pos)
            else:self.seek(self.pos)
        elif self.curves.trace is self.trace:
            self.seek(self.pos)
        if getattr(self,'reveal_after_filter',None) is not None:
            target=self.reveal_after_filter
            self.reveal_after_filter=None
            target,animate=target if isinstance(target,tuple) else (target,False)
            self.locate(target,animate=animate)
    def selected(self,idx,old):
        if not self.auto:self.clicked(idx)
    def clicked(self,idx):
        if idx.isValid() and not self.auto:
            self.pause();self.locate(self.model.ids[idx.row()],animate=True)
    def sync(self):
        if not self.trace or self.cur<0:return
        j=bisect_right(self.model.ids,self.cur)-1
        self.auto=True
        try:
            if j<0:
                self.table.clearSelection()
                self.clear_detail('尚未到达首条匹配报文。' if self.model.ids else '没有匹配的报文，请修改筛选条件。')
                return
            idx=self.model.index(j,0)
            if self.table.currentIndex()!=idx or not self.table.selectionModel().isSelected(idx):
                if self.follow.isChecked():
                    self.table.selectionModel().setCurrentIndex(idx,self.table.selectionModel().SelectionFlag.ClearAndSelect|self.table.selectionModel().SelectionFlag.Rows)
                else:
                    self.table.selectionModel().select(idx,self.table.selectionModel().SelectionFlag.ClearAndSelect|self.table.selectionModel().SelectionFlag.Rows)
            if self.follow.isChecked() and (self.table.visualRect(idx).bottom()>self.table.viewport().height() or self.table.visualRect(idx).top()<0):
                self.table.scrollTo(idx,QAbstractItemView.ScrollHint.PositionAtCenter)
        finally:self.auto=False
        # 时间轴按通道连续回放，详情、复制和链接始终指向表格高亮行。
        target=self.model.ids[j]
        if target!=self.shown:
            self.shown=target
            self.details(self.trace.rows[target])
    def clear_detail(self,message):
        self.shown=None
        self.badge.clear()
        self.detail.setPlainText(message)
    def bind_channel(self,ch):
        if self.bound!=ch:
            self.bound=ch;self.curves.bind(self.trace,ch)
            self.manage.setText(f'曲线 · {len(self.curves.keys)}')
    def locate(self,i,t=None,animate=False):
        if not self.trace:return
        r=self.trace.rows[i]
        self.pos=r.time if t is None else t
        changed=self.cur!=i
        self.cur=i
        self.bind_channel(r.ch)
        self.curves.cursor_time=self.pos;self.curves.index=i;self.curves.update()
        self.flow.show_state(r.snap,self.pos,self.timer.isActive() or animate)
        self.clock.setText(f'{self.pos:07.3f} / {self.trace.duration:07.3f} s')
        with QSignalBlocker(self.timeline):self.timeline.setValue(round(1000000*self.pos/(self.trace.duration or 1)))
        if changed or not self.timer.isActive() or not self.table.currentIndex().isValid():
            self.sync()
    def seek(self,t,manual=True):
        if not self.trace:return
        if manual:self.pause()
        t=max(0,min(t,self.trace.duration))
        j=bisect_right(self.channel_times,t)-1
        if j<0:
            self.cur=-1;self.pos=t
            if self.channels.currentIndex():self.bind_channel(self.channels.currentData())
            self.flow.show_state(Snapshot(),t,False);self.curves.index=-1;self.curves.cursor_time=t;self.curves.update()
            self.clock.setText(f'{t:07.3f} / {self.trace.duration:07.3f} s')
            with QSignalBlocker(self.timeline):self.timeline.setValue(round(t*1000000/(self.trace.duration or 1)))
            self.clear_detail('该通道尚无数据');self.table.clearSelection();return
        self.locate(self.channel_ids[j],t)
    def slide(self,v):
        if self.trace:self.seek(v*self.trace.duration/1000000)
    def step(self,delta):
        if self.job or not self.trace or not self.model.ids:return
        self.pause()
        ids=self.model.ids
        j=bisect_left(ids,self.cur)-1 if delta<0 else bisect_right(ids,self.cur)
        self.locate(ids[max(0,min(j,len(ids)-1))],animate=True)
    def jump_stage(self,name):
        if not self.trace:return
        self.pause()
        for i in self.channel_ids:
            if self.trace.rows[i].snap.stage==name:self.reveal(i,True);return
        self.notify('日志中未见该阶段')
    def reveal(self,i,animate=False):
        if i not in self.model.ids:
            with QSignalBlocker(self.search):self.search.clear()
            with QSignalBlocker(self.types):self.types.setCurrentIndex(0)
            self.reveal_after_filter=(i,animate)
            self.filter()
        else:self.locate(i,animate=animate)
    def configure_curves(self):
        if self.job or not self.trace:return
        from ChargeScope.picker import Picker
        self.pause()
        dialog=Picker(self.curves,self)
        if dialog.exec() and dialog.picked:
            self.curves.set_keys(dialog.picked)
            self.manage.setText(f'曲线 · {len(dialog.picked)}')
            self.scroller.verticalScrollBar().setValue(0)
        dialog.deleteLater()
    def next_start(self):
        if not self.trace:return
        self.pause()
        for i in self.trace.starts:
            if i>self.cur and (not self.channels.currentIndex() or self.trace.rows[i].ch==self.channels.currentData()):
                self.reveal(i,True)
                self.notify('已定位下一段充电流程 · '+channel(self.trace.rows[i].ch))
                return
        self.notify('后面没有识别到新的充电流程')
    def next_stop(self):
        if not self.trace:return
        self.pause()
        for i in self.channel_ids:
            if i>self.cur and self.trace.rows[i].stop:self.reveal(i,True);return
        self.notify('后面没有中止报文')
    def pause(self):
        if self.timer.isActive():
            self.timer.stop();self.play.setIcon(icon('play','white'))
    def toggle(self):
        if self.search.hasFocus() and self.sender()!=self.play:
            self.search.insert(" ")
            return
        if self.job or not self.trace:return
        if self.timer.isActive():self.pause();return
        if self.pos>=self.trace.duration:self.seek(0)
        self.last=time.monotonic()
        self.play.setIcon(icon('pause','white'));self.timer.start()
    def tick(self):
        now=time.monotonic()
        t=self.pos+(now-self.last)*float(self.rate.currentText()[:-1]);self.last=now
        self.seek(t,False)
        if t>=self.trace.duration:self.pause()

    def details(self,r,reset=True):
        from ChargeScope.details import render
        self.badge.setText(f'{standard_name(r.snap.protocol)} · {r.snap.stage}')
        if reset:self.opened=set()
        bar=self.detail.verticalScrollBar()
        old=bar.value()
        self.detail.setHtml(render(r,self.opened))
        bar.setValue(0 if reset else old)
    def copy_details(self,*args):
        from ChargeScope.details import render
        from PySide6.QtGui import QTextDocument
        if self.shown is None:return
        doc=QTextDocument()
        doc.setHtml(render(self.trace.rows[self.shown],full=True))
        text=doc.toPlainText()
        cb=QApplication.clipboard()
        cb.setText(text)
        if cb.text().replace('\r\n','\n')==text.replace('\r\n','\n'):
            self.notify('已复制报文详情')
        else:
            self.detail.setHtml(doc.toHtml())
            self.detail.setFocus()
            self.detail.selectAll()
            self.notify('系统未确认复制，已选中详情，可按 Ctrl+C 重试',True)
    def link(self,url):
        self.pause()
        if self.shown is None:return
        if url.scheme()=='source':self.reveal(int(url.path()))
        elif url.scheme()=='toggle':
            self.opened.symmetric_difference_update({url.path()})
            self.details(self.trace.rows[self.shown],False)

def application():
    app=QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(PROJECT);app.setApplicationDisplayName(f'{PROJECT} · {AUTHOR}')
    app.setApplicationVersion(__version__);app.setOrganizationName(AUTHOR);app.setStyle('Fusion');app.setFont(font(13));app.setStyleSheet(STYLE)
    return app
if __name__=='__main__':
    app=application()
    window=Window(sys.argv[1] if len(sys.argv)>1 else None)
    window.show()
    sys.exit(app.exec())
