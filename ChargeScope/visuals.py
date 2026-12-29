"""Qt 矢量图标、工程图与有缓存的时间曲线。"""
from PySide6.QtCore import Qt,QRectF,QPointF,QVariantAnimation,QEasingCurve,Signal
from PySide6.QtGui import (QIcon,QColor,QPen,QPainter,QFont,QPainterPath,QPolygonF,QPixmap,QLinearGradient,QImageWriter)
from PySide6.QtWidgets import QWidget,QToolButton,QSlider
from bisect import bisect_right
from itertools import groupby
from math import sin
from .engine import PHASES,OLD_PHASES,Snapshot

BLUE='#0576ef'
INK='#202735'
DIM='#697589'
GREEN='#008c76'
RED='#db4652'
COLORS=('#096bd4',GREEN,'#ba6519','#8151cc','#bc3f61','#0085a2','#478219','#5955aa','#bb4b19','#4275a0')*2
STANDARDS={'V2':'GB/T 27930.2—2024','附录 M':'GB/T 27930—2015 · 附录 M'}
NO=Qt.PenStyle.NoPen
MID=Qt.AlignmentFlag.AlignCenter
LEFT=Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter

def font(size,bold=False,family='Microsoft YaHei UI'):
    f=QFont(family)
    f.setFamilies([family,'Microsoft YaHei UI','Microsoft YaHei','SimHei','Noto Sans CJK SC'])
    f.setPixelSize(size)
    if bold:f.setWeight(QFont.Weight.DemiBold)
    return f
def pen(c,w=1):
    return QPen(QColor(c),w,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin)
def box(p,x,y,w,h,r,color):
    p.setPen(NO)
    p.setBrush(QColor(color))
    p.drawRoundedRect(QRectF(x,y,w,h),r,r)
def standard_name(protocol):
    return STANDARDS.get(protocol,'当前标准待识别')
def label(p,x,y,w,h,text,c=INK,px=13,bold=False,align=MID,fam='Microsoft YaHei UI'):
    p.setFont(font(px,bold,fam))
    p.setPen(QColor(c))
    p.drawText(QRectF(x,y,w,h),align,text)
def poly(p,pts,c,w=2,fill=False):
    pts=QPolygonF([QPointF(*pair) for pair in pts])
    p.setPen(pen(c,w))
    p.setBrush(QColor(c) if fill else Qt.BrushStyle.NoBrush)
    if fill:p.drawPolygon(pts)
    else:p.drawPolyline(pts)
def symbol(key,c=INK,size=24):
    a=QPixmap(size,size)
    a.fill(Qt.GlobalColor.transparent)
    p=QPainter(a)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size/24,size/24)
    if key=='logo':
        gradient=QLinearGradient(1,1,23,23)
        gradient.setColorAt(0,QColor('#259bff'))
        gradient.setColorAt(1,QColor('#0053d0'))
        p.setBrush(gradient);p.setPen(NO);p.drawRoundedRect(QRectF(.2,.2,23.6,23.6),6,6)
        poly(p,[(3.5,13),(7,13),(10,6),(13.6,18),(16.2,11),(20.5,11)],'white',1.85)
    elif key=='play':poly(p,[(8,5),(19,12),(8,19)],c,1,True)
    elif key=='pause':
        for i in (7,14):box(p,i,5,3.5,14,1,c)
    elif key in ('prev','next'):
        if key=='next':p.translate(24,0);p.scale(-1,1)
        poly(p,[(17,6),(8,12),(17,18)],c,1.3,True)
        poly(p,[(6,6),(6,18)],c)
    elif key=='folder':
        poly(p,[(3,18),(3,5),(9,5),(11,8),(20,8),(20,10),(6,10),(3,19),(19,19),(22,10),(20,10)],c,1.65)
    elif key=='save':
        poly(p,[(3,15),(3,20),(21,20),(21,15)],c,1.8)
        poly(p,[(12,3),(12,15)],c,1.8);poly(p,[(7,10),(12,15),(17,10)],c,1.8)
    elif key=='search':
        p.setPen(pen(c,2));p.drawEllipse(QRectF(4,4,12,12));p.drawLine(15,15,20,20)
    elif key=='demo':
        p.setPen(pen(c,1.7));p.drawEllipse(QRectF(2.5,2.5,19,19))
        poly(p,[(10,8),(16,12),(10,16)],c,1,True)
    elif key=='reset':
        p.setPen(pen(c,2));p.drawArc(QRectF(4,4,16,16),160*16,-300*16)
        poly(p,[(3,4),(4,10),(9,9)],c,2)
    elif key=='stop':
        p.setPen(pen(c,1.8));p.drawEllipse(QRectF(3,3,18,18));p.drawLine(12,7,12,13);p.drawPoint(12,16)
    elif key=='down':poly(p,[(7,10),(12,15),(17,10)],c)
    p.end()
    return a
def icon(key,c=INK):
    return QIcon(symbol(key,c,96))
def make_ico(path):
    w=QImageWriter(str(path),b'ico')
    if not w.write(symbol('logo',INK,256).toImage()):raise OSError(w.errorString())

class Timeline(QSlider):
    def mousePressEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton:
            self.setSliderDown(True);self.mouseMoveEvent(e)
    def mouseMoveEvent(self,e):
        if self.isSliderDown():
            self.setValue(round(self.maximum()*(e.position().x()-6)/max(1,self.width()-12)))
    def mouseReleaseEvent(self,e):
        self.setSliderDown(False)

class Flow(QWidget):
    jump=Signal(str)
    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setMinimumHeight(140)
        self.s=Snapshot()
        self.cursor_time=0
        self.steps=PHASES
        self.focus=-1
        self.hover=-1
        self.hover_focus=-1.0
        self.anim=QVariantAnimation(self)
        self.anim.setDuration(260)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(self.move_focus)
        self.hover_anim=QVariantAnimation(self)
        self.hover_anim.setDuration(150)
        self.hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.hover_anim.valueChanged.connect(self.move_hover)
    def move_focus(self,x):
        self.focus=float(x);self.update()
    def move_hover(self,x):
        self.hover_focus=float(x);self.update()
    @staticmethod
    def status_items(s):
        if s.protocol=='附录 M':
            return [('车辆允许',s.allow[0],'允许','禁止'),('充电机允许',s.allow[1],'允许','暂停')]
        return [(key,val,'锁止' if i==4 else '闭合','解锁' if i==4 else '断开')
                for i,(key,val) in enumerate(zip(('K1','K2','K5','K6','电子锁'),s.switches))]
    def show_state(self,s,t,animate):
        steps=OLD_PHASES if s.protocol=='附录 M' else PHASES
        idx=steps.index(s.stage) if s.stage in steps else -1
        if self.s.stage!=s.stage or self.steps!=steps or not animate:
            self.anim.stop()
            if animate and self.focus>=0 and idx>=0 and steps==self.steps:
                self.anim.setStartValue(float(self.focus));self.anim.setEndValue(float(idx));self.anim.start()
            else:self.focus=idx
        self.s,self.steps,self.cursor_time=s,steps,t
        self.update()
    def hit(self,e):
        x,y=e.position().toTuple()
        start=260
        return int((x-start)*len(self.steps)/(self.width()-start-14)) if start<=x<self.width()-14 and 10<=y<=46 else -1
    def mouseMoveEvent(self,e):
        target=self.hit(e)
        if target!=self.hover:
            if self.hover_focus>=0 and target>=0:
                self.hover_anim.stop();self.hover_anim.setStartValue(self.hover_focus)
                self.hover_anim.setEndValue(float(target));self.hover_anim.start()
            else:
                self.hover_anim.stop();self.move_hover(target)
            self.hover=target
        self.setCursor(Qt.CursorShape.PointingHandCursor if self.hover>=0 else Qt.CursorShape.ArrowCursor)
    def leaveEvent(self,e):
        self.hover_anim.stop();self.hover=-1;self.move_hover(-1)
    def mousePressEvent(self,e):
        if self.hit(e)>=0:self.jump.emit(self.steps[self.hit(e)])
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w=self.width()
        s=self.s
        start=260;dx=(w-start-14)/len(self.steps)
        color=RED if s.stage=='中止' else GREEN if s.stage in ('能量传输','充电') else BLUE
        badge=QRectF(14,11,236,35)
        first,last=('#075fcf','#278cff') if s.protocol=='V2' else ('#875711','#c18426') if s.protocol=='附录 M' else ('#586b80','#8193a7')
        gradient=QLinearGradient(badge.topLeft(),badge.bottomRight());gradient.setColorAt(0,QColor(first));gradient.setColorAt(1,QColor(last))
        p.setPen(NO);p.setBrush(gradient);p.drawRoundedRect(badge,9,9)
        label(p,14,11,236,35,standard_name(s.protocol),'white',13,True)
        box(p,start,11,w-start-14,35,10,'#f3f6fa')
        if self.hover>=0 and self.hover_focus>=0:box(p,start+2+self.hover_focus*dx,13,dx-4,31,8,'#e7eef6')
        if self.focus>=0:
            rect=QRectF(start+2+self.focus*dx,13,dx-4,31)
            first,last=('#ffd8dc','#ffe9eb') if color==RED else ('#c4eee1','#daf6ee') if color==GREEN else ('#c7e2ff','#e1efff')
            gradient=QLinearGradient(rect.topLeft(),rect.bottomRight());gradient.setColorAt(0,QColor(first));gradient.setColorAt(1,QColor(last))
            p.setPen(NO);p.setBrush(gradient);p.drawRoundedRect(rect,8,8)
            if s.flowing:
                pulse=0.18+0.20*(sin(self.cursor_time*5.5)+1)/2
                edge=QColor(color);edge.setAlphaF(pulse)
                p.setPen(QPen(edge,1.3));p.setBrush(Qt.BrushStyle.NoBrush);p.drawRoundedRect(rect.adjusted(.5,.5,-.5,-.5),8,8)
        for j,title in enumerate(self.steps):
            active=s.stage==title
            label(p,start+j*dx,11,dx,35,title,color if active else DIM,13,active)
        cy=(self.height()+44)/2
        p.save();p.translate(23,cy-35)
        # 桩体、线缆与车辆
        length=w*.32-60
        p.setPen(pen('#566f8c',2));p.setBrush(QColor('#eaf2fc'))
        p.drawRoundedRect(QRectF(10,6,37,54),6,6)
        box(p,16,13,25,14,3,'#365477')
        poly(p,[(20,21),(24,21),(27,17),(30,23),(33,19),(37,19)],'#83eadb',1.5)
        poly(p,[(30,32),(23,42),(29,42),(26,51),(35,39),(29,39)],BLUE,1,True)
        box(p,6,59,45,5,2,'#546a83')
        poly(p,[(47,19),(53,19),(58,24),(58,44),(length-109,44)],'#95aabe',3)
        if s.flowing:
            direction=-1 if s.reverse else 1
            for j in range(int((length-172)/24)+1):
                x=64+j*24+(self.cursor_time*50*direction)%24
                if x<length-112:poly(p,[(x-4*direction,39),(x+direction,44),(x-4*direction,49)],GREEN,2.5)
        p.translate(length-110,0)
        car=QPainterPath(QPointF(1,51));car.lineTo(3,41)
        car.cubicTo(5,35,13,34,23,32);car.lineTo(40,16);car.quadTo(44,13,53,13)
        car.lineTo(73,13);car.quadTo(80,13,91,27);car.lineTo(106,34)
        car.quadTo(112,36,111,55);car.lineTo(3,55);car.closeSubpath()
        p.setPen(pen('#496784',2));p.setBrush(QColor('#dcecff'));p.drawPath(car)
        poly(p,[(32,31),(45,18),(59,18),(59,31)],'#6484a7',1,True)
        poly(p,[(64,18),(74,18),(87,30),(64,30)],'#6484a7',1,True)
        for x in (23,90):
            box(p,x-10,44,20,20,10,'#344d69');box(p,x-5,49,10,10,5,'#c2d2e3')
        box(p,42,37,30,13,3,'white')
        if s.soc is not None:box(p,44,39,max(0,26*s.soc/100),9,1,GREEN)
        box(p,72,41,2,5,1,'#748aa1')
        p.restore()
        step=w*.125
        for i,(cap,val,unit) in enumerate([('电压',s.voltage,'V'),('电流',s.current,'A'),('荷电状态',s.soc,'%')]):
            x=w*.32+step*i
            label(p,x,cy-30,step,20,cap,DIM,12)
            label(p,x,cy-8,step,34,'—' if val is None else f'{val:g} {unit}',INK,23,True,MID,'Segoe UI')
        x=w*.715
        box(p,x-12,cy-28,1,56,0,'#e6ebf0')
        states=self.status_items(s)
        bw=(w-x-12)/len(states)
        for i,(key,val,on,off) in enumerate(states):
            cx=x+i*bw;c=DIM if val is None else GREEN if val else RED
            label(p,cx,cy-29,bw,20,key,DIM,12)
            name='未知' if val is None else on if val else off
            box(p,cx+bw/2-19,cy+6,7,7,4,c)
            label(p,cx+6,cy-3,bw,24,name,c,12,True)
        notice=s.pending and '申请 '+s.pending or ('已暂停' if s.paused and s.stage in ('充电','能量传输') else '车辆放电' if s.flowing and s.reverse else '唤醒' if s.stage=='唤醒' else '')
        if notice:
            label(p,78,cy-29,max(90,length-166),20,notice,color,11,True)
        p.end()

class Curves(QWidget):
    seek=Signal(float)
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(174)
        self.setMouseTracking(True)
        self.cursor_time=self.duration=0
        self.curves={}
        self.keys=[]
        self.cache=None
        self.left=218
        self.buttons=[]
        self.index=0
        self.saved={}
        self.ch=None
        self.trace=None
        self.hover_time=None
        self.sampling={}
    configure=Signal()
    def defaults(self):
        results=[]
        preferred={
            'V':('PGI76_OutputVoltage','SPN3081_CCS_MeasuredVoltage'),
            'A':('PGI76_ChargeCurrent','SPN3082_CCS_MeasuredCurrent'),
            '%':('PGI74_SOC','SPN3078_SOC'),
        }
        for unit,names in preferred.items():
            picked=[]
            for name in names:
                key=next((k for k in self.curves if k[1]==name and k[2]==unit),None)
                if key is not None:
                    results.append(key);picked.append(key)
            if not picked:
                # 固定数据库以外的变体仍保留单协议回退。
                keys=[k for k in self.curves if k[2]==unit]
                fallback=max(keys,key=lambda k:(k[1].startswith(('PGI76_','PGI74_','PGI88_','PGI87_')),len(self.curves[k])),default=None)
                if fallback is not None:results.append(fallback)
        return results or [None,None,None]
    def set_keys(self,keys):
        if not 1<=len(keys)<=20:raise ValueError('请选择 1 至 20 条曲线')
        self.keys=list(keys)
        self.saved[self.ch]=list(keys)
        while len(self.buttons)>len(keys):
            b=self.buttons.pop();b.hide();b.deleteLater()
        while len(self.buttons)<len(keys):
            i=len(self.buttons);c=COLORS[i]
            b=QToolButton(self)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet('QToolButton {text-align:left;color:'+c+';background:transparent;border:0;font-size:12px;font-weight:600} QToolButton:hover{background:#f0f5fc;border-radius:6px}')
            b.clicked.connect(self.configure.emit)
            self.buttons.append(b);b.show()
        self.setMinimumHeight(max(174,len(keys)*50+26 if len(keys)>3 else 174))
        for i,k in enumerate(keys):self.choose(i,k)
        self.arrange()
    def choose(self,i,k):
        self.keys[i]=k
        b=self.buttons[i]
        name=k[1] if k else '选择信号'
        alias={
            'PGI76_OutputVoltage':'输出电压  ·  V2','PGI76_ChargeCurrent':'充电电流  ·  V2','PGI74_SOC':'荷电状态  ·  V2',
            'SPN3081_CCS_MeasuredVoltage':'充电机输出电压  ·  附录 M',
            'SPN3082_CCS_MeasuredCurrent':'充电机输出电流  ·  附录 M','SPN3078_SOC':'电池荷电状态  ·  附录 M',
        }
        b.setText(b.fontMetrics().elidedText(alias.get(name,name),Qt.TextElideMode.ElideRight,165)+'  ▾')
        b.setToolTip(name+'  /  点击管理曲线')
        self.cache=None;self.update()
    def bind(self,trace,ch):
        if self.trace is not trace:self.saved.clear()
        self.trace=trace;self.ch=ch
        self.hover_time=None
        self.sampling={}
        self.duration=trace.duration
        self.curves={k:v for k,v in trace.curves.items() if k[0]==ch}
        self.set_keys(self.saved.get(ch) or self.defaults())
    def arrange(self):
        for i,b in enumerate(self.buttons):b.setGeometry(16,round(4+(self.height()-26)*i/len(self.keys)),193,23)
    def resizeEvent(self,e):
        self.cache=None;self.arrange()
    def px(self,t):return self.left+(self.width()-self.left-25)*t/(self.duration or 1)
    @staticmethod
    def sampling_limit(pts):
        gaps=sorted(b[0]-a[0] for a,b in zip(pts,pts[1:]) if b[0]>a[0])
        typical=gaps[(len(gaps)-1)//2] if gaps else 1
        # 默认信号周期为 0.05～10 s；用较低半区避免少量跨阶段空档把阈值抬高。
        return min(30.0,max(2.5,typical*4))
    @classmethod
    def split_samples(cls,pts):
        if not pts:return 0,[]
        limit=cls.sampling_limit(pts);parts=[];start=0
        for i in range(1,len(pts)):
            if pts[i][0]-pts[i-1][0]>limit:
                parts.append(pts[start:i]);start=i
        parts.append(pts[start:]);return limit,parts
    @staticmethod
    def cursor_sample(pts,j,time,limit):
        if j<0:return None
        if time-pts[j][0]>limit:return None
        if j+1<len(pts) and pts[j+1][0]-pts[j][0]>limit:return None
        return pts[j]
    def mouseMoveEvent(self,e):
        self.setCursor(Qt.CursorShape.CrossCursor if e.position().x()>=self.left else Qt.CursorShape.ArrowCursor)
        if e.buttons()&Qt.MouseButton.LeftButton:self.mousePressEvent(e)
        x=e.position().x()
        value=max(0,min(self.duration,self.duration*(x-self.left)/(self.width()-self.left-25))) if x>=self.left else None
        if value!=self.hover_time:self.hover_time=value;self.update()
    def leaveEvent(self,e):
        if self.hover_time is not None:self.hover_time=None;self.update()
    def mousePressEvent(self,e):
        self.seek.emit(max(0,min(self.duration,self.duration*(e.position().x()-self.left)/(self.width()-self.left-25))))
    def render_static(self):
        ratio=self.devicePixelRatioF()
        w,h=self.width(),self.height()
        self.cache=QPixmap(round(w*ratio),round(h*ratio))
        self.cache.setDevicePixelRatio(ratio);self.cache.fill(Qt.GlobalColor.transparent)
        p=QPainter(self.cache);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        dy=(h-26)/max(1,len(self.keys))
        self.ranges=[]
        for j in range(11):
            t=self.duration*j/10
            x=self.px(t) if self.duration else self.left+(w-self.left-25)*j/10
            poly(p,[(x,11),(x,h-26)],'#ecf0f6',1)
            if self.duration or not j:label(p,x-25,h-25,50,20,f'{t:.1f}',DIM,11,False,MID,'Consolas')
        for i,k in enumerate(self.keys):
            y=i*dy
            poly(p,[(14,y+dy),(w-19,y+dy)],'#e6ebf0',1)
            pts=self.curves.get(k,[])
            if not pts:
                self.ranges.append((0,1))
                label(p,self.left,y,w-self.left-20,dy,'暂无采样',DIM,12)
                continue
            lo=min(q[1] for q in pts);hi=max(q[1] for q in pts)
            if hi==lo:lo-=1;hi+=1
            self.ranges.append((lo,hi))
            limit,parts=self.split_samples(pts);self.sampling[k]=limit
            c=COLORS[i]
            for part in parts:
                # 每个连续采样段、每个像素保留极值和边界，防止短尖峰被平均掉。
                if len(part)>w*3:
                    thin=[]
                    for _,group in groupby(part,key=lambda q:int(self.px(q[0]))):
                        first=last=low=high=next(group)
                        for last in group:
                            if last[1]<low[1]:low=last
                            if last[1]>high[1]:high=last
                        thin.extend(sorted({first,last,low,high},key=lambda q:q[2]))
                else:thin=part
                xy=[(self.px(t),y+dy-8-(dy-20)*(v-lo)/(hi-lo)) for t,v,_ in thin]
                if len(xy)==1:box(p,xy[0][0]-3,xy[0][1]-3,6,6,3,c)
                else:
                    g=QLinearGradient(0,y,0,y+dy)
                    g.setColorAt(0,QColor('#21'+c[1:]));g.setColorAt(1,QColor('#03'+c[1:]))
                    p.setPen(NO);p.setBrush(g)
                    p.drawPolygon(QPolygonF([QPointF(a,b) for a,b in xy+[(xy[-1][0],y+dy),(xy[0][0],y+dy)]]))
                    poly(p,xy,c,1.8)
        p.end()
    def paintEvent(self,e):
        if self.cache is None:self.render_static()
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.drawPixmap(0,0,self.cache)
        if self.hover_time is not None:
            hx=self.px(self.hover_time)
            guide=QPen(QColor('#91a4ba'),1,Qt.PenStyle.DashLine);guide.setDashPattern([4,4]);p.setPen(guide)
            p.drawLine(QPointF(hx,8),QPointF(hx,self.height()-25))
            tip_x=max(self.left,min(self.width()-82,hx-38));box(p,tip_x,5,76,20,6,'#e8f0f8')
            label(p,tip_x,5,76,20,f'{self.hover_time:.3f} s','#405a75',11,True,MID,'Consolas')
        dy=(self.height()-26)/max(1,len(self.keys))
        x=self.px(self.cursor_time)
        poly(p,[(x,8),(x,self.height()-25)],'#e3515b',1.35)
        poly(p,[(x-4,6),(x+4,6),(x,12)],RED,1,True)
        for i,k in enumerate(self.keys):
            pts=self.curves.get(k,[])
            j=bisect_right(pts,self.index,key=lambda q:q[2])-1
            limit=self.sampling.get(k,self.sampling_limit(pts)) if pts else 0
            sample=self.cursor_sample(pts,j,self.cursor_time,limit)
            val=f'{sample[1]:g} {k[2]}' if sample is not None else '—'
            if sample is not None and not k[2]:
                sig=self.trace.db.catalog[k[1:]][1]
                code=sample[1]
                if code in sig.choices:val=f'{code:g} · {sig.choices[code]}'
            p.setFont(font(15,True))
            val=p.fontMetrics().elidedText(val,Qt.TextElideMode.ElideRight,178)
            label(p,25,i*dy+23,185,dy-24,val,INK,16,True,LEFT,'Segoe UI')
        p.end()
