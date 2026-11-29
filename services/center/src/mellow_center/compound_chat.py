"""Deterministic execution for an explicit calendar interval plus a literal note."""
from datetime import datetime, timedelta, timezone
import hashlib
import re
from zoneinfo import ZoneInfo

from .domain import Problem, require, validate_record
from .vault import now

_COMPOUND = re.compile(
    r'^(今天|明天|后天)([0-9]{1,2})[:：]([0-5][0-9])\s*[-–—至到]\s*'
    r'([0-9]{1,2})[:：]([0-5][0-9])\s*([^，,；;。！？?\n]{1,80})[，,；;]\s*'
    r'(?:(?:也|顺便|另外|同时|请|帮我|给我)\s*)*'
    r'(?:记一条笔记|记个笔记|记下(?:来)?|记录一条笔记|写一条笔记)\s*[:：]?\s*'
    r'([^，,；;。！？?\n]{1,2000})[。！!]?$'
)
_UNSAFE_EVENT = re.compile(r'怎么|如何|建议|推荐|是否|吗|么|呢|这句|不|别|忘记|如果|假如|比如|例如|他说|她说|取消|没空|可能|也许|打算|能不能|改到|改成|推迟|提前|每周|每天|每星期|[“”"「」『』]')
_UNSAFE_NOTE = re.compile(r'[“”"「」『』]|^(?:请|先)?(?:不要|不用|不必|别|如果|假如|比如|例如)|他说|她说|那句话|(?:然后|另外|顺便|并且|同时|再|还要)\s*(?:也|请|帮我|给我)*(?:记下|记一|记到|记录|写|加|建|设|提醒|保存|取消|改|安排|告诉|查|问)')
_PLACE = re.compile(r'^(?:去|在)\s*(.+?)\s*(打网球|打羽毛球|打篮球|踢足球|开会|吃饭|上课|跑步|游泳|健身)(.*)$')


def actions(source, preferences):
    if (source['kind'], source['mode'], source['space'], source['data'].get('role')) != (
            'message', 'normal', 'personal', 'user'):
        return None
    if source['data'].get('origin') is not None or source['data'].get('discussion') is not None:
        return None
    match = _COMPOUND.fullmatch(source['data']['text'].strip())
    if match is None:
        return None
    label, hour, minute, end_hour, end_minute, title, note = match.groups()
    title, note = title.strip(), note.strip()
    if not title or not note or _UNSAFE_EVENT.search(title) or _UNSAFE_NOTE.search(note):
        return None
    zone = ZoneInfo(preferences.get('timezone', 'Asia/Shanghai'))
    sent_at = datetime.fromisoformat(source.get('occurred_at') or source['updated_at']).astimezone(zone)
    day = sent_at + timedelta(days=('今天', '明天', '后天').index(label))
    try:
        start = day.replace(hour=int(hour), minute=int(minute), second=0, microsecond=0)
        end = day.replace(hour=int(end_hour), minute=int(end_minute), second=0, microsecond=0)
    except ValueError:
        return None
    if not sent_at < start < end:
        return None
    location = ''
    place = _PLACE.fullmatch(title)
    if place:
        location = place[1].strip()
        title = (place[2] + place[3]).strip()
    return {
        'create_event': ('event', {'text': title, 'start': start.astimezone(timezone.utc).isoformat(),
                                  'end': end.astimezone(timezone.utc).isoformat(), 'location': location,
                                  'all_day': False, 'status': 'confirmed'}),
        'create_note': ('context', {'title': '随手记', 'body': note, 'domain': 'general',
                                   'layer': 'active', 'sensitivity': 'ordinary',
                                   'sync': True, 'ai': False, 'tags': []}),
    }


def execute(state, job, source, instructions):
    from .domain import source_valid

    ref = {'id': source['id'], 'revision': job['source_revision']}
    device = state['devices'].get(job['device_id'])
    require(device and not device['revoked'] and device['expires_at'] > now()
            and source['space'] in device['spaces'], 'PERMISSION_REVOKED', 403)
    require(source_valid(state, ref), 'SOURCE_INVALIDATED', 409)
    only = job['options'].get('compound_action')
    results = {}
    for tool, (kind, data) in instructions.items():
        digest = hashlib.sha256(f"{ref['id']}:{ref['revision']}:{tool}".encode()).hexdigest()[:32]
        record_id = 'compound-' + digest
        key = 'compound:' + digest
        if key in state['receipts'] or record_id in state['records'] or record_id in state['deleted']:
            results[tool] = {'status': 'executed', 'record_id': record_id}
            continue
        if only is not None and tool != only:
            continue
        try:
            if kind == 'event':
                require(datetime.fromisoformat(data['start']) > datetime.fromisoformat(now()), 'PLAN_TIME_PAST')
            row = dict(id=record_id, kind=kind, space=source['space'], mode='normal',
                       revision=1, updated_at=now(), data=data)
            validate_record(state, row, internal=True)
        except Problem as error:
            results[tool] = {'status': 'error', 'reason': error.code}
            continue
        state['records'][record_id] = row
        results[tool] = {'status': 'executed', 'record_id': record_id}
        state['receipts'][key] = {'hash': digest, 'result': results[tool], 'space': source['space'],
                                  'created_at': now()}
    reply_id = 'compound-reply-' + hashlib.sha256(f"{ref['id']}:{ref['revision']}".encode()).hexdigest()[:32]
    reply = state['records'].get(reply_id)
    if reply_id not in state['deleted']:
        summary = '\n'.join(('日程' if tool == 'create_event' else '笔记') +
                            ('已保存。' if outcome['status'] == 'executed' else '未保存，可重试。')
                            for tool, outcome in results.items())
        if reply is None or reply['data']['text'] != summary:
            state['records'][reply_id] = dict(id=reply_id, kind='message', space=source['space'],
                mode='source_only', revision=reply['revision'] + 1 if reply else 1, updated_at=now(),
                data={'text':summary,'role':'assistant','conversation_id':source['data']['conversation_id'],
                      **({'topic_links':source['data']['topic_links']} if 'topic_links' in source['data'] else {})})
    job.update(state='succeeded', action_results=results, result_id=reply_id, finished_at=now(), partial='')
    state['seq'] += 1
