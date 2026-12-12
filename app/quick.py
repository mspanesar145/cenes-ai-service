from datetime import datetime, timedelta
import re

CATEGORIES = {
    'birthday': ('birthday', 'birth day', 'janamdin', 'जन्मदिन'),
    'wedding': ('wedding', 'marriage', 'vyah', 'viah', 'shaadi', 'shadi', 'ਵਿਆਹ', 'शादी'),
    'baby_shower': ('baby shower', 'god bharai'),
    'anniversary': ('anniversary',),
    'party': ('party', 'celebration', 'engagement'),
}

def matches_category(event, category):
    text = ' '.join(str(event.get(k) or '') for k in ('title', 'description')).casefold()
    terms = CATEGORIES[category] if category != 'all' else tuple(t for ts in CATEGORIES.values() for t in ts)
    return any(re.search(r'(?<!\w)' + re.escape(t) + r'(?!\w)', text) for t in terms)

async def quick(client, q, now):
    rows, truncated = await client.events()
    start = (now-timedelta(days=now.weekday())).replace(hour=0,minute=0,second=0,microsecond=0)
    if q.action == 'next_week': start += timedelta(days=7)
    end = start + timedelta(days=7)
    if q.action == 'celebrations':
        f = q.event_filter
        period = f.period if f else 'all'
        if period == 'all': start = end = None
        elif period == 'upcoming': start, end = now, None
        elif period == 'next_week': start += timedelta(days=7); end = start + timedelta(days=7)
        elif period == 'this_month':
            start = now.replace(day=1,hour=0,minute=0,second=0,microsecond=0)
            end = (start+timedelta(days=32)).replace(day=1)
        elif period == 'custom':
            start = datetime.combine(f.start_date, datetime.min.time(), now.tzinfo)
            end = datetime.combine(f.end_date+timedelta(days=1), datetime.min.time(), now.tzinfo)
    matches = []
    for e in rows:
        if q.action == 'celebrations':
            if e.get('eventType') == 'ME_TIME' or not matches_category(e, f.category if f else 'all'): continue
        try:
            a = datetime.fromisoformat(e['startTime'].replace('Z','+00:00'))
            b = datetime.fromisoformat(e['endTime'].replace('Z','+00:00'))
            if not a.tzinfo or not b.tzinfo or b < a: continue
            if (start is not None and b <= start) or (end is not None and a >= end): continue
        except (KeyError, ValueError, TypeError): continue
        matches.append((a, {k:e.get(k) for k in ('id','title','description','location','startTime','endTime','status','eventType','imageUrl')}))
    matches.sort(key=lambda pair: pair[0])
    events = [e for _,e in matches[:30]]
    limited = truncated or len(matches)>30
    answer = f'{len(events)} matching events.' if events else 'No matching events found.'
    if limited: answer += ' Results are limited; more events may exist.'
    return {'answer':answer,'draft':None,'sources':[],'events':events,'truncated':limited,'usage':{'input_tokens':0,'output_tokens':0}}
