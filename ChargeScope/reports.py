"""中文阅读报表：分组、事件、概览和带色标的 Excel 工作簿。"""
from . import AUTHOR, ATTRIBUTION, RELEASE_VERSION, REPOSITORY
from .engine import channel, ident

# 旧表头继续识别，防止历史解析报告被当成原始 CAN 日志导入。
LEGACY_REPORT = '相对时间(s),通道,方向,CAN ID,PGI,报文,中文名称,类型,阶段,电压(V),电流(A),SOC(%),解析,状态,数据(HEX)'
LEGACY_SIGNALS = '相对时间(s),通道,报文,PGI,信号名,中文含义,原码,物理值,单位,起始位,位宽,SPN'
PREVIOUS_REPORT = '相对时间(s),记录号,通道,阶段,中文名称,状态,解析摘要,电压(V),电流(A),SOC(%),方向,类型,报文,PGI,CAN ID,数据(HEX)'
PREVIOUS_SIGNALS = '相对时间(s),记录号,通道,阶段,中文名称,中文含义,物理值,单位,枚举或说明,报文,PGI,信号名,原码,起始位,位宽,SPN'

REPORT = '记录号,相对时间(s),通道,阶段,事件,报文分组,中文名称,解析摘要,电压(V),电流(A),SOC(%),报文方向,报文形态,报文,PGI,CAN ID,数据(HEX)'
SIGNALS = '记录号,相对时间(s),通道,阶段,事件,中文名称,中文含义,物理值,单位,枚举或说明,报文分组,报文,PGI,信号名,原码,起始位,位宽,SPN'
EVENTS = '记录号,相对时间(s),通道,阶段,事件,报文分组,中文名称,解析摘要,报文'
OVERVIEW = '通道,阶段,开始记录号,结束记录号,首次(s),末次(s),区间时长(s),物理帧,逻辑整包,中止行,待核查行'

LOGIC_RAW = '逻辑 ID 不作为物理帧解码'
PHASE_COLORS = {
    '唤醒': '#E2F0D9', '版本协商': '#DDEBF7', '握手': '#D9EAF7', '辨识': '#DDEBF7',
    '功能协商': '#E2F0D9', '参数配置': '#E2F0D9', '鉴权': '#E4DFEC', '预约': '#E4DFEC',
    '回路检测': '#FFF2CC', '供电': '#FFF2CC', '预充': '#FCE4D6', '充电准备': '#FCE4D6',
    '充电': '#D9EAD3', '能量传输': '#D9EAD3', '暂停': '#FFF2CC', '结束': '#E7E6E6', '中止': '#F8CBCB',
}


def code(r):
    return '' if r.pgi is None else f'0x{r.pgi:02X}'


def substantive_issues(r):
    """逻辑 ID 的伴随原帧是组包所需的原始记录，不单独算作待核查异常。"""
    return [item for item in r.issues if item != LOGIC_RAW]


def event(r):
    flags = []
    if r.sources:
        flags.append('整包')
    if r.stop:
        flags.append('中止')
    if substantive_issues(r):
        flags.append('待核查')
    if flags:
        return ' · '.join(flags)
    if LOGIC_RAW in r.issues:
        return '逻辑原帧'
    return ''


def group(r):
    """稳定的报文用途分组，便于与随阶段变化的运行状态分列阅读。"""
    n = r.name
    if r.stop or n in ('BST', 'CST'):
        return '中止处理'
    if n in ('BSD', 'CSD', 'BEM', 'CEM'):
        return '结束与故障'
    if n.endswith('VersionNegotiation'):
        return '版本协商'
    if n in ('CHM', 'BHM'):
        return '握手'
    if n in ('CRM', 'BRM'):
        return '车辆辨识'
    if r.kind == '分帧' or n.endswith('_CONTROL') or n.startswith('TPCM'):
        return '传输与确认'
    if n == 'LM_11':
        return '功能协商'
    if n in ('CML', 'BCP', 'BCL', 'LM_21', 'LM_22', 'LM_23', 'LM_24'):
        return '参数与需求'
    if n in ('LM_34', 'LM_37', 'LM_38'):
        return '鉴权'
    if n == 'LM_41':
        return '预约'
    if n in ('BCS', 'CCS', 'BSM', 'BMV', 'BMT', 'BSP', 'BRO', 'CRO', 'CTS'):
        return '运行与电池状态'
    if r.msg is None:
        return '逻辑原帧' if LOGIC_RAW in r.issues else '其他报文'
    title = r.title
    if any(word in title for word in ('电子锁', '接触器', '唤醒', '状态', '检测', '基本信息', '输出能力', '暂停', '恢复')):
        return '状态与监测'
    if any(word in title for word in ('阶段请求', '确认结果', '协商', '鉴权', '预约')):
        return '阶段控制'
    return '其他报文'


def direction(r):
    if r.msg is not None:
        return '车辆 → 充电机' if r.msg.sender == 'EVCC' else '充电机 → 车辆'
    return '记录端发送 (Tx)' if r.direction == 'Tx' else '记录端接收 (Rx)'


def shape(r):
    if r.sources:
        return '重组整包'
    if r.kind == '分帧':
        return '传输分片'
    if LOGIC_RAW in r.issues:
        return '逻辑 ID 原帧'
    return '单帧'


def _label(value):
    text = value.s.label
    return text if len(text) <= 18 else text[:17] + '…'


def brief(r):
    """把多字段长包从无量纲数字串改成“字段 值”的可读摘要。"""
    if r.stop and r.pgi in (3, 4):
        parts = r.summary.split(' · ')
        return ' · '.join(parts[2:5]) if len(parts) >= 5 else r.summary
    if r.kind == '分帧' and r.name in ('LM_SECC', 'LM_EVCC', 'TPCM_DT') and r.data and r.data[0]:
        return r.summary.partition(' · ')[0]
    if r.name in ('BEM', 'CEM'):
        return '、'.join(v.s.label + ' ' + v.text for v in r.values if v.raw and v.s.length == 2) or '未置位'
    if r.name == 'LM_11':
        return '、'.join(x for x in r.summary.split('、') if not x.endswith(' —'))
    if r.name in ('BMV', 'BMT', 'BSP', 'BRM') or r.name.endswith('VersionNegotiation') or r.name == 'CTS':
        return r.summary
    values = [v for v in r.values if not v.s.selector and v.text and v.text != '—']
    if 1 < len(values) <= 10:
        return ' · '.join(f'{_label(v)} {v.text}' for v in values)
    return r.summary


def compact(r):
    # 只在本行出现测量值时填写数值列，不能将历史值当成本帧实测。
    V = A = S = None
    for v in r.values:
        n = v.s.name
        if v.number is None:
            continue
        if n.endswith(('_OutputVoltage', '_MeasuredVoltage', '_SupplyVoltage', '_SystemVoltage')) or n in ('SPN2822_Voltage', 'SPN3075_Voltage'):
            V = v.number
        if n.endswith(('_MeasuredCurrent', '_SupplyCurrent')) or n == 'SPN3076_Current':
            A = v.number
        if n.endswith('_ChargeCurrent') and not (r.pgi == 0x88 and r.snap.reverse):
            A = v.number
        if n == 'PGI88_DischargeCurrent' and r.snap.reverse:
            A = v.number
        if n.endswith(('_SOC', '_EndSOC')):
            S = v.number
    data = r.hex if len(r.data) <= 16 else ' '.join(f'{b:02X}' for b in r.data[:16]) + f' …（共 {len(r.data)} B）'
    return [r.index + 1, round(r.time, 9), channel(r.ch), r.snap.stage, event(r), group(r), r.title,
            brief(r), V, A, S, direction(r), shape(r), r.name, code(r), '0x' + ident(r.fid), data]


def fields(r):
    for v in r.values:
        s = v.s
        yield [r.index + 1, round(r.time, 9), channel(r.ch), r.snap.stage, event(r), r.title, s.label,
               v.number, s.unit, v.text if v.number is None else '', group(r), r.name, code(r), s.name,
               f'0x{v.raw:0{(s.length + 3) // 4}X}', s.start, s.length, s.attr.get('SPN', '')]


def overview(items):
    """按频道和阶段切分连续区间；重复进入同一阶段时保留各自的时间段。"""
    runs = []
    current = None
    for r in items:
        key = (channel(r.ch), r.snap.stage)
        if current is None or current[0] != key:
            current = [key, [key[0], key[1], r.index + 1, r.index + 1, r.time, r.time, 0.0, 0, 0, 0, 0]]
            runs.append(current)
        row = current[1]
        row[3] = r.index + 1
        row[5] = r.time
        row[6] = row[5] - row[4]
        row[7] += not bool(r.sources)
        row[8] += bool(r.sources)
        row[9] += bool(r.stop)
        row[10] += bool(substantive_issues(r))
    for _, row in runs:
        yield row, 2 if row[9] else 3 if row[10] else 0


def key_event(r):
    special = bool(r.stop or substantive_issues(r) or r.sources)
    transition = (r.name in ('CHM', 'BHM', 'CRM', 'BRM', 'CTS', 'BRO', 'CRO', 'BST', 'CST', 'BSD', 'CSD', 'BEM', 'CEM')
                  or r.name.endswith('VersionNegotiation'))
    return special or transition


def workbook(dest, items):
    import math
    import unicodedata
    import xlsxwriter
    from functools import lru_cache

    @lru_cache(maxsize=16384)
    def lines(value, width):
        size = len(value) if value.isascii() else sum(2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in value)
        return max(1, math.ceil(size / max(4, width - 4)))

    # 常规日志在内存工作簿中连续写 XML 明显更快；超大日志改用常量内存模式，
    # 防止数万行报文展开成几十万信号后占用过多内存。
    estimate=len(items)*17+sum(len(r.values) for r in items)*18
    with xlsxwriter.Workbook(str(dest), {'constant_memory': estimate>750_000, 'strings_to_urls': False, 'strings_to_formulas': False}) as wb:
        wb.set_properties({
            'title': f'ChargeScope {RELEASE_VERSION} 离线回放报告', 'subject': 'GB/T 27930.2—2024 充电通信日志离线分析',
            'author': AUTHOR, 'manager': AUTHOR, 'company': AUTHOR,
            'comments': f'{ATTRIBUTION} · {RELEASE_VERSION} · {REPOSITORY} · 解码数据源：27930_2024_MIX_V2.dbc',
            'hyperlink_base': REPOSITORY,
        })

        def style(**opts):
            return wb.add_format({'font_name': 'Microsoft YaHei UI', 'font_size': 10, 'valign': 'vcenter',
                                  'font_color': '#20344D', **opts})

        brand = style(bold=True, font_size=16, font_color='white', bg_color='#17365D', indent=1)
        note = style(bg_color='#EAF1F8', font_color='#314D67', indent=1, text_wrap=True)
        head = style(bold=True, font_color='white', bg_color='#1F5D8C', align='center', text_wrap=True,
                     border=1, border_color='#173F61')
        row_bg = {'normal': '#FFFFFF', 'alt': '#F4F8FC', 'whole': '#F0F8EC', 'issue': '#FFF0E8',
                  'stop': '#FDE9E9', 'warn': '#FFF5DD', 'logic': '#F5F7FA'}
        cell_formats = {}
        phase_formats = {}
        event_formats = {}

        def cell_format(tone, kind):
            key = (tone, kind)
            if key not in cell_formats:
                attrs = {'bg_color': row_bg[tone], 'indent': 1, 'text_wrap': True,
                         'bottom': 1, 'bottom_color': '#DCE5EE'}
                if kind == 'time':
                    attrs.update(num_format='0.000000', align='right')
                elif kind == 'number':
                    attrs.update(num_format='0.0########', align='right', bold=True, font_color='#006B61')
                elif kind == 'count':
                    attrs.update(num_format='#,##0', align='right')
                elif kind == 'center':
                    attrs.update(align='center')
                cell_formats[key] = style(**attrs)
            return cell_formats[key]

        for phase, color in PHASE_COLORS.items():
            phase_formats[phase] = style(bg_color=color, bold=True, align='center', text_wrap=True,
                                         bottom=1, bottom_color='#CAD6E2', font_color='#183A57')
        for key, color, foreground in (
            ('stop', '#C94B4B', 'white'), ('issue', '#F4B183', '#7B2D00'), ('whole', '#70AD47', 'white'),
            ('logic', '#D9E2F3', '#244773'), ('plain', '#FFFFFF', '#20344D'),
        ):
            event_formats[key] = style(bg_color=color, font_color=foreground, bold=key != 'plain', align='center',
                                       text_wrap=True, bottom=1, bottom_color='#CAD6E2')

        def setup(name, widths, tint, title_suffix, subtitle, freeze_cols=4, paper=8):
            sheet = wb.add_worksheet(name)
            sheet.hide_gridlines(2)
            sheet.set_tab_color(tint)
            sheet.set_zoom(85)
            sheet.set_landscape()
            sheet.set_paper(paper)
            sheet.set_margins(0.25, 0.25, 0.55, 0.55)
            sheet.repeat_rows(0, 2)
            sheet.repeat_columns(0, min(freeze_cols - 1, len(widths) - 1))
            sheet.freeze_panes(3, freeze_cols)
            sheet.set_footer(f'&LChargeScope · {AUTHOR}&R第 &P 页 / 共 &N 页')
            for i, size in enumerate(widths):
                sheet.set_column(i, i, size)
            sheet.set_row(0, 38)
            sheet.set_row(1, 34)
            sheet.set_row(2, 32)
            sheet.merge_range(0, 0, 0, len(widths) - 1, 'ChargeScope    /    ' + name + title_suffix, brand)
            sheet.merge_range(1, 0, 1, len(widths) - 1, subtitle, note)
            return sheet

        def put(sheet, row, col, value, fmt):
            """已知报表类型，直接走 XlsxWriter 的专用写入器。"""
            if value is None or value == '':
                sheet.write_blank(row, col, None, fmt)
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                sheet.write_number(row, col, value, fmt)
            else:
                sheet.write_string(row, col, str(value), fmt)

        def tone(r, index):
            if r.stop:
                return 'stop'
            if substantive_issues(r):
                return 'issue'
            if r.sources:
                return 'whole'
            if LOGIC_RAW in r.issues:
                return 'logic'
            return 'alt' if index % 2 else 'normal'

        def event_key(r):
            if r.stop:
                return 'stop'
            if substantive_issues(r):
                return 'issue'
            if r.sources:
                return 'whole'
            if LOGIC_RAW in r.issues:
                return 'logic'
            return 'plain'

        # 概览按连续阶段区间展示，重复进入同一阶段时保留各自的时间段。
        ov_widths = [12, 15, 12, 12, 14, 14, 15, 11, 11, 10, 11]
        whole = sum(bool(r.sources) for r in items)
        warnings = sum(bool(substantive_issues(r)) for r in items)
        logical = sum(LOGIC_RAW in r.issues for r in items)
        title = f'     物理帧 {len(items) - whole:,}    逻辑整包 {whole:,}    中止 {sum(bool(r.stop) for r in items):,}    待核查 {warnings:,}    逻辑原帧 {logical:,}'
        subtitle = (f'作者 Miki-Hunter · {REPOSITORY} · 解码数据源：27930_2024_MIX_V2.dbc    ｜    '
                    '按通道和推断阶段列出连续区间；记录号以完整回放序列为准。')
        ov = setup('回放概览', ov_widths, '#17365D', title, subtitle)
        ov.write_row(2, 0, OVERVIEW.split(','), head)
        last = 2
        for last, (values, _) in enumerate(overview(items), 3):
            ov.set_row(last, 24)
            bg = 'stop' if values[9] else 'issue' if values[10] else 'alt' if last % 2 else 'normal'
            for col, value in enumerate(values):
                if col == 1:
                    fmt = phase_formats.get(value, cell_format(bg, 'center'))
                else:
                    kind = 'time' if col in (4, 5, 6) else 'count' if col >= 7 else 'center' if col in (0, 2, 3) else 'text'
                    fmt = cell_format(bg, kind)
                put(ov, last, col, value, fmt)
        if last > 2:
            ov.autofilter(2, 0, last, len(ov_widths) - 1)

        def standard_sheet(name, columns, widths, rows, tint, description, empty_text):
            from itertools import chain
            sheet = setup(name, widths, tint, '', description)
            labels = columns.split(',')
            sheet.write_row(2, 0, labels, head)
            rows = iter(rows)
            try:
                pending = [next(rows)]
            except StopIteration:
                sheet.merge_range(3, 0, 3, len(widths) - 1, empty_text, note)
                return sheet
            last = 2
            for last, (r, values) in enumerate(chain(pending, rows), 3):
                if last >= 1048576:
                    raise ValueError('超过 Excel 行数上限，请缩小筛选范围')
                height = max((lines(x, w) for x, w in zip(values, widths) if isinstance(x, str)), default=1)
                sheet.set_row(last, min(405, max(24, 13 + 15 * height)))
                bg = tone(r, last)
                for col, value in enumerate(values):
                    if col == 3:
                        fmt = phase_formats.get(value, cell_format(bg, 'center'))
                    elif col == 4:
                        fmt = event_formats[event_key(r)]
                    else:
                        label = labels[col]
                        kind = 'number' if label in ('电压(V)', '电流(A)', 'SOC(%)', '物理值') else 'time' if label == '相对时间(s)' else 'center' if label in ('通道', '记录号', 'PGI', '起始位', '位宽') else 'text'
                        fmt = cell_format(bg, kind)
                    put(sheet, last, col, value, fmt)
            sheet.autofilter(2, 0, last, len(widths) - 1)
            return sheet

        replay_widths = [10, 14, 9, 14, 16, 16, 25, 52, 11, 11, 9, 18, 16, 15, 8, 13, 43]
        standard_sheet('报文回放', REPORT, replay_widths, ((r, compact(r)) for r in items), '#2E75B6',
                       '红色＝中止，橙色＝待核查，绿色＝重组整包，浅蓝＝逻辑 ID 原帧。空白测量值表示本帧未提供；报文方向来自数据库发送方定义。',
                       '当前筛选范围内没有报文。')

        event_widths = [10, 14, 9, 14, 16, 16, 25, 58, 15]
        standard_sheet('关键事件', EVENTS, event_widths,
                       ((r, [compact(r)[i] for i in (0, 1, 2, 3, 4, 5, 6, 7, 13)]) for r in items if key_event(r)),
                       '#C0504D', '集中查看中止、待核查、重组整包、握手辨识和时间同步。逻辑 ID 的伴随原帧保留在“报文回放”，不在这里重复列出。',
                       '当前筛选范围内没有关键事件。')

        signal_widths = [10, 14, 9, 14, 16, 24, 32, 17, 10, 30, 16, 15, 8, 41, 20, 10, 9, 10]
        standard_sheet('信号明细', SIGNALS, signal_widths, ((r, row) for r in items if r.values for row in fields(r)), '#008C76',
                       '每行一个字段。先看阶段、事件和中文含义，再横向核对物理值、单位、枚举说明与信号原名、原码和位位置。',
                       '当前筛选范围内没有可解码的信号。')
