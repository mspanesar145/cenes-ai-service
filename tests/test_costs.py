from app.costs import estimate
from app.config import settings
from decimal import Decimal

def test_estimate(monkeypatch):
    monkeypatch.setattr(settings,'input_usd_per_million',1)
    monkeypatch.setattr(settings,'output_usd_per_million',2)
    monkeypatch.setattr(settings,'cached_usd_per_million',0.5)
    assert estimate(100,50,20)==Decimal('0.00019')

def test_missing_price(monkeypatch):
    monkeypatch.setattr(settings,'input_usd_per_million',None)
    assert estimate(100,0,0) is None
