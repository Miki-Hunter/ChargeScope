"""信号目录与有序的曲线选择。"""
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog,QLabel,QLineEdit,QCheckBox,QTableWidget,QTableWidgetItem,
    QListWidget,QVBoxLayout,QHBoxLayout,QPushButton,QAbstractItemView,QHeaderView)
from .visuals import font,DIM,BLUE,icon
from .engine import channel
from .dictionary import database

def fuzzy(text,terms):
    score=0
    for word in terms:
        if word in text:continue
        i=-1
        for c in word:
            i=text.find(c,i+1)
            if i<0:return None
        score+=1
    return score

class Picker(QDialog):
    def __init__(self,curves,parent=None):
        super().__init__(parent)
        self.setWindowTitle('选择曲线信号')
        self.setMinimumSize(790,460);self.resize(960,600)
        self.setStyleSheet('QDialog{background:#f5f7fa} QListWidget,QTableWidget{background:white; border:1px solid #dfe6ee; border-radius:8px; outline:none;} QListWidget::item{padding:6px;} QListWidget::item:selected{background:#dfedff;color:#202735;}')
        self.graph=curves
        self.all=[]
        self.picked=[k for k in curves.keys if k]
        for (name,unit),(m,s) in database().catalog.items():
            k=(curves.ch,name,unit)
            p=s.mux[0] if '_SM_' in m.name and s.mux else m.frame_id if m.name.startswith('LM_') and m.frame_id<256 else None
            desc=database().pgi.get(p,m.title)
            text=f'{s.name} {s.label} {m.frame_id:08X} {m.name} {desc} {unit}'.casefold()
            self.all.append((k,s.name,s.label,m.name,len(curves.curves.get(k,())),text))
        self.all.sort(key=lambda r:(-r[4],r[3],r[1]))
        root=QVBoxLayout(self);root.setContentsMargins(18,16,18,16);root.setSpacing(12)
        title=QLabel(f'{channel(curves.ch)}   /   信号目录');title.setFont(font(19,True))
        root.addWidget(title)
        top=QHBoxLayout();root.addLayout(top)
        self.query=QLineEdit();self.query.setClearButtonEnabled(True)
        self.query.setPlaceholderText('模糊搜索信号名、中文含义、ID、报文名或单位')
        self.query.addAction(icon('search',DIM),QLineEdit.ActionPosition.LeadingPosition)
        top.addWidget(self.query)
        self.active=QCheckBox('仅看有有效采样的信号');top.addWidget(self.active)
        self.total=QLabel();top.addWidget(self.total)
        body=QHBoxLayout();root.addLayout(body,1)
        self.grid=QTableWidget(0,4)
        self.grid.setHorizontalHeaderLabels(['信号名','中文含义','所属报文','采样'])
        self.grid.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.grid.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.grid.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.grid.verticalHeader().hide();self.grid.verticalHeader().setDefaultSectionSize(30)
        self.grid.setAlternatingRowColors(True);self.grid.setShowGrid(False)
        self.grid.setColumnWidth(0,192);self.grid.setColumnWidth(2,124);self.grid.setColumnWidth(3,59)
        self.grid.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
        body.addWidget(self.grid,1)
        rhs=QVBoxLayout();body.addLayout(rhs)
        self.count=QLabel();self.count.setFont(font(14,True));rhs.addWidget(self.count)
        self.chosen=QListWidget();self.chosen.setFixedWidth(268)
        self.chosen.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.chosen.model().rowsMoved.connect(self.reordered)
        rhs.addWidget(self.chosen)
        row=QHBoxLayout();rhs.addLayout(row)
        def button(box,text,fn,primary=False):
            b=QPushButton(text);b.setAutoDefault(False)
            b.clicked.connect(fn)
            if primary:b.setObjectName('primary')
            b.setCursor(Qt.CursorShape.PointingHandCursor);box.addWidget(b)
            return b
        button(row,'添加 →',self.add);button(row,'移除',self.remove);button(row,'清空',self.clear)
        footer=QHBoxLayout();root.addLayout(footer)
        self.hint=QLabel('双击添加或移除，拖动右侧列表调整顺序。无采样时显示空轨道。')
        self.hint.setStyleSheet('color:#697589');footer.addWidget(self.hint,1)
        button(footer,'恢复默认',self.restore);button(footer,'取消',self.reject)
        self.ok=button(footer,'应用曲线',self.accept,True)
        self.grid.cellDoubleClicked.connect(lambda *_:self.add())
        self.chosen.itemDoubleClicked.connect(lambda *_:self.remove())
        self.debounce=QTimer(self);self.debounce.setInterval(120);self.debounce.setSingleShot(True)
        self.debounce.timeout.connect(self.refresh)
        self.query.textChanged.connect(lambda *_:self.debounce.start())
        self.query.returnPressed.connect(self.enter)
        self.active.toggled.connect(self.refresh)
        self.render_chosen()
        self.refresh()
        self.query.setFocus()
    def enter(self):
        self.debounce.stop();self.refresh();self.add()
    def refresh(self):
        terms=self.query.text().casefold().split()
        found=[]
        for r in self.all:
            if self.active.isChecked() and not r[4]:continue
            score=fuzzy(r[-1],terms)
            if score is not None:found.append((score,r))
        found.sort(key=lambda z:z[0])
        self.results=[a for _,a in found]
        self.grid.setUpdatesEnabled(False)
        self.grid.setRowCount(len(found))
        for j,(k,name,title,msg,n,_) in enumerate(self.results):
            for i,txt in enumerate((name,title,msg,str(n) if n else '—')):
                item=QTableWidgetItem(txt)
                item.setToolTip(f'{msg} · {name}\n{title}  {k[2]}')
                if i==3 or not n:item.setForeground(QColor(BLUE if n else DIM))
                self.grid.setItem(j,i,item)
        self.total.setText(f'{len(found)} / {len(self.all)}')
        if found:self.grid.selectRow(0);self.grid.scrollToTop()
        self.grid.setUpdatesEnabled(True)
    def reordered(self,*args):
        self.picked=[self.chosen.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.chosen.count())]
    def render_chosen(self):
        self.chosen.clear()
        for k in self.picked:
            self.chosen.addItem(k[1]+('  ·  '+k[2] if k[2] else ''))
            item=self.chosen.item(self.chosen.count()-1)
            item.setData(Qt.ItemDataRole.UserRole,k);item.setToolTip(k[1])
        self.count.setText(f'已选 {len(self.picked)} / 20 条')
        self.ok.setEnabled(bool(self.picked))
    def add(self):
        j=self.grid.currentRow()
        if j<0:return
        k=self.results[j][0]
        if k in self.picked:
            self.chosen.setCurrentRow(self.picked.index(k));return
        if len(self.picked)>=20:
            self.hint.setText('最多 20 条，请先移除一条。');return
        self.picked.append(k);self.render_chosen();self.chosen.setCurrentRow(len(self.picked)-1)
    def remove(self):
        j=self.chosen.currentRow()
        if self.picked:
            self.picked.pop(j);self.render_chosen()
            if self.picked:self.chosen.setCurrentRow(min(j,len(self.picked)-1))
    def clear(self):
        self.picked=[];self.render_chosen()
    def restore(self):
        self.picked=[k for k in self.graph.defaults() if k];self.render_chosen()
