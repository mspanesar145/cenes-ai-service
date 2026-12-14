from fastapi.testclient import TestClient
from app.main import app
from app.config import settings
from app.models import Draft
import pytest

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings,'mock_mode',True)
    return TestClient(app)

def test_health(client): assert client.get('/actuator/health').json()['status']=='UP'
def test_chat(client):
    r=client.post('/api/v1/ai/chat',json={'message':'My schedule'},headers={'Authorization':'Bearer local-demo'})
    assert r.status_code==200 and 'mock' in r.json()['answer']
def test_auth(client): assert client.post('/api/v1/ai/chat',json={'message':'hello'}).status_code in (401,403)
def test_timezone(client): assert client.post('/api/v1/ai/chat',json={'message':'hello','timezone':'invalid'},headers={'Authorization':'Bearer local-demo'}).status_code==422
def test_draft_invalid():
    with pytest.raises(ValueError): Draft(title='test',startTime='2027-01-01T10:00:00Z',endTime='2027-01-01T09:00:00Z',timezone='UTC')
def test_search(client): assert client.post('/api/v1/ai/search',json={'message':'birthday'},headers={'Authorization':'Bearer local-demo'}).json()=={'events':[]}
def test_stream(client): assert 'event: result' in client.post('/api/v1/ai/chat/stream',json={'message':'hello'},headers={'Authorization':'Bearer local-demo'}).text


def test_calendar_disabled():
    from app.agent import TOOLS
    assert "calendar" not in {t["name"] for t in TOOLS}

def test_verified_guests():
    from app.agent import resolve_guests
    uid='12345678-1234-1234-1234-123456789abc'
    d=Draft(title='Dinner',startTime='2027-01-01T10:00:00Z',endTime='2027-01-01T12:00:00Z',timezone='UTC',guest_names=['Neha'])
    assert resolve_guests(d,[{'userId':uid,'displayName':'Neha'}],'owner')==[{'userId':uid,'displayName':'Neha'}]
    with pytest.raises(ValueError): resolve_guests(d,[],'owner')

def test_conversation_id_optional():
    from app.models import Question
    assert Question(message='hello').conversation_id is None

def test_multilingual_lexical():
    from app.search_language import lexical_query
    assert 'wedding' in lexical_query('ਵਿਆਹ')
    assert 'birthday' in lexical_query('जन्मदिन')

def test_index_privacy():
    from app.rag import indexable
    event={'eventType':'NORMAL','visibility':'SHARED_WITH_MEMBERS','status':'ACTIVE'}
    assert indexable(event)
    for change in ({'eventType':'ME_TIME'},{'visibility':'PRIVATE'},{'status':'DELETED'},{'visibility':None}):
        assert not indexable({**event,**change})
