from datetime import datetime, timedelta, timezone
import asyncio

async def reconnect(client):
    friends, (events, truncated) = await asyncio.gather(client.friends(), client.events())
    now = datetime.now(timezone.utc)
    seen = {}
    past = []
    for e in events:
        try:
            end = datetime.fromisoformat(e['endTime'].replace('Z','+00:00'))
            if end < now and e.get('eventType') != 'ME_TIME' and e.get('status') != 'CANCELLED' and e.get('myInvitationStatus') in ('ACCEPTED',None):
                past.append((end,e))
        except (ValueError, KeyError, TypeError): continue
    past.sort(key=lambda x:x[0], reverse=True)
    for end,e in past[:30]:
        members = await client.members(e['id'])
        for m in members:
            if m.get('status') == 'ACCEPTED':
                seen.setdefault(str(m['userId']),end)
    candidates = [{'name':f.get('displayName') or 'Friend','last_shared_event':seen[str(f['userId'])].date().isoformat()} for f in friends if str(f['userId']) in seen and now-seen[str(f['userId'])]>=timedelta(days=30)]
    candidates.sort(key=lambda x:x['last_shared_event'])
    answer = 'Consider reconnecting with these friends based on past accepted event invitations (not confirmed attendance):\n' + '\n'.join(f"{x['name']} — {x['last_shared_event']}" for x in candidates[:5]) if candidates else 'No reconnect suggestions found in the available event history.'
    return {'answer':answer+'\nHistory is limited to the latest 30 past events.', 'draft':None,'sources':[],'usage':{'input_tokens':0,'output_tokens':0}}
