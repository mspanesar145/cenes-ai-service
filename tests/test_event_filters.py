import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo
from app.models import Question
from app.quick import quick, matches_category
import pytest

class Client:
    async def events(self):
        return [dict(id='1',title='Vyah',startTime='2026-12-16T08:30:00Z',endTime='2026-12-16T09:30:00Z',imageUrl='/image/1'),dict(id='2',title='Birthday',startTime='2026-12-17T08:30:00Z',endTime='2026-12-17T09:30:00Z')],False

def test_filter():
    q=Question(message='Find events',action='celebrations',event_filter={'category':'wedding','period':'custom','start_date':'2026-12-16','end_date':'2026-12-16'})
    r=asyncio.run(quick(Client(),q,datetime(2026,12,12,tzinfo=ZoneInfo('Asia/Kolkata'))))
    assert [e['id'] for e in r['events']]==['1']
    assert r['events'][0]['imageUrl']=='/image/1'
    assert r['usage']['input_tokens']==0

def test_word_boundary():
    assert not matches_category({'title':'thirdparty'},'party')
    assert matches_category({'title':'Vyah'},'wedding')

def test_invalid_range():
    with pytest.raises(ValueError): Question(message='Find events',action='celebrations',event_filter={'period':'custom','start_date':'2026-12-17','end_date':'2026-12-16'})
