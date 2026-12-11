from datetime import datetime,timedelta
from .rag import document
async def quick(client,q,now):
    rows,truncated=await client.events()
    start=(now-timedelta(days=now.weekday())).replace(hour=0,minute=0,second=0,microsecond=0)
    if q.action=='next_week': start+=timedelta(days=7)
    matches=[]
    for e in rows:
        if q.action=='celebrations':
            if e.get('eventType')=='ME_TIME': continue
            text=' '.join(str(e.get(k) or '') for k in ('title','description')).casefold()
            if not any(k in text for k in ('birthday','wedding','marriage','baby shower','anniversary','party','celebration','engagement','vyah','viah','shaadi','shadi','ਵਿਆਹ','शादी')): continue
        else:
            try:
                a=datetime.fromisoformat(e['startTime'].replace('Z','+00:00')); b=datetime.fromisoformat(e['endTime'].replace('Z','+00:00'))
                if not (a<start+timedelta(days=7) and b>start): continue
            except (KeyError,ValueError,TypeError): continue
        matches.append(document(e))
    matches.sort(key=lambda e:str(e.get('startTime')))
    answer='\n'.join(f"• {e['title']} — {e['startTime']}" for e in matches[:30]) or 'No matching events found.'
    if truncated or len(matches)>30: answer+='\nResults are limited; more events may exist.'
    return {'answer':answer,'draft':None,'sources':[],'events':matches[:30],'truncated':truncated or len(matches)>30,'usage':{'input_tokens':0,'output_tokens':0}}
