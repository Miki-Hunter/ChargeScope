"""详情默认展示数据。字段注释和值表按需展开。"""
from html import escape as esc
from .engine import channel,ident
from .dictionary import LM,SM
def heading(text):
    return '<p style="margin:9px 0 4px;color:#576680;font-size:12px"><b>'+text+'</b></p>'
def mono(text):
    return '<span style="font-family:Consolas;color:#435771">'+esc(text)+'</span>'
def action(target,caption):
    return f'<a style="color:#096bd4;text-decoration:none" href="{target}">{esc(caption)}</a>'
def render(r,opened=(),full=False):
    f=r.frame
    title=esc(r.label)
    source=f'{esc(channel(r.ch))}　{r.direction}　{r.time:.6f} s　#{r.index+1}'
    lines=[f'<b style="font-size:15px;color:#096bd4">{title}</b>',
           f'<div style="color:#697589">{source}</div>']
    if r.issues:lines.append('<p style="color:#b92f46"><b>! '+esc(r.status)+'</b></p>')
    if r.stop or r.name in ('LM_11','LM_34','LM_37','LM_38','LM_41','BRM','CTS','BEM','CEM') or r.name.endswith('VersionNegotiation') or r.kind=='分帧':
        if r.summary:lines.append('<p style="margin:6px 0;color:#9c3041"><b>'+esc(r.summary)+'</b></p>' if r.stop else '<p style="margin:6px 0">'+esc(r.summary)+'</p>')
    if r.snap.pending:lines.append('待确认 '+esc(r.snap.pending))
    if r.sources:
        lines.append(f'<div>{action("source:"+str(r.sources[0]),"返回包头 #"+str(r.sources[0]+1))}　{len(r.sources)-1} 分片 · {len(r.data)} 字节</div>')
    flags=[s for x,s in ((f.is_extended_id,'扩展帧'),(not f.is_extended_id,'标准帧'),(f.is_fd,'FD'),(f.bitrate_switch,'BRS'),(f.error_state_indicator,'ESI'),(f.is_remote_frame,'RTR'),(f.is_error_frame,'Error')) if x]
    info=f'{"逻辑" if r.sources else "CAN"} ID　{ident(r.fid)}　{r.name}'
    lines.append(heading(info))
    expanded=full or 'raw' in opened
    if len(r.data)<=16 or expanded:lines.append(mono(r.hex))
    else:lines.append(mono(r.data[:12].hex(' ').upper()+' … '))
    if len(r.data)>16 and not full:lines.append(action('toggle:raw','收起' if expanded else '查看全部 HEX'))
    meta='meta' in opened or full
    if not full:lines.append('<div style="margin:5px 0">'+action('toggle:meta','收起帧定义 ▴' if meta else '帧定义与来源 ▾')+'</div>')
    if meta:
        if r.sources:lines.append('来源行 '+', '.join(str(j+1) for j in r.sources))
        else:lines.append(f'{" / ".join(flags)}　DLC {f.dlc}　源帧 {r.line}　时间 {f.timestamp:.9f}')
        if r.msg:lines.append(f'<div>{r.msg.sender} → {r.msg.signals[0].receivers[0]}　'+esc(r.msg.comment)+'</div>')
    visible=[(j,v) for j,v in enumerate(r.values) if not (v.s.selector and r.fid in SM or r.fid in LM and v.s.start==0)]
    if r.kind=='分帧' and not full and any(v.s.name.startswith(('Payload','Data')) for j,v in visible):
        lines.append('<p>'+action('toggle:fragment','折叠分片字段 ▴' if 'fragment' in opened else '查看分片字段 ▾')+'</p>')
        if 'fragment' not in opened:visible=[]
    if visible:lines.append(heading('信号　/　物理值与原码'))
    for j,v in visible:
        s=v.s
        key=str(j)
        show=key in opened or full
        raw=f'0x{v.raw:0{(s.length+3)//4}X}'
        cap=s.label
        if r.name=='LM_11':cap=s.comment.split('：',1)[-1].split('。')[0]
        if r.name in ('BST','CST'):cap=s.choices.get(1,cap)
        if r.kind=='分帧' and s.name.startswith(('Data','Payload')):cap=s.name
        title=esc(cap) if full else action('toggle:'+key,cap+(' ▴' if show else ' ▾'))
        name=mono(s.name) if cap!=s.name else ''
        lines.append('<table width="100%" cellspacing="0" cellpadding="3"><tr bgcolor="#f2f6fc"><td>'+title+
                     '</td><td align="right"><b>'+esc(v.text)+'</b></td></tr><tr><td style="font-size:12px">'+name+
                     '</td><td align="right">'+mono(raw)+'</td></tr></table>')
        if show:
            spn=s.attr.get('SPN')
            note=f'bit {s.start} | {s.length}　× {s.scale:g} {s.offset:+g}'+(f'　SPN {spn}' if spn else '')
            lines.append('<div style="color:#637188;font-size:12px;margin:4px 1px 8px">'+esc(note)+'<br>'+esc(s.comment))
            if s.choices and not all(x in s.comment for x in s.choices.values()):
                lines.append('<br>'+'　'.join(esc(f'0x{k:X} {x}') for k,x in s.choices.items()))
            lines.append('</div>')
    if r.pgi and r.values and (r.fid in SM or r.fid in LM):
        if not full:lines.append('<p>'+action('toggle:pgi','收起 PGI 定义 ▴' if 'pgi' in opened else 'PGI 定义 ▾')+'</p>')
        if full or 'pgi' in opened:
            s=r.values[0].s
            lines.append(mono(s.name+f'　0x{r.pgi:02X}')+'<br>'+esc(s.comment))
            if not full:lines.append('<br>'+'　'.join(esc(str(x)) for x in s.choices.values()))
    return '<div style="line-height:135%">'+''.join(lines)+'</div>'
