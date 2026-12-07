"""Invalidation worker: no privileged reads or user tokens in Kafka."""
import json
from uuid import UUID
from .config import settings as s

def main():
    import psycopg
    from confluent_kafka import Consumer
    c=Consumer({'bootstrap.servers':s.kafka_bootstrap_servers,'group.id':'cenes-ai-invalidation','enable.auto.commit':False,'auto.offset.reset':'earliest'})
    c.subscribe([s.kafka_topic])
    try:
        while True:
            m=c.poll(1)
            if m is None: continue
            if m.error(): raise RuntimeError('Kafka consumer error')
            data=json.loads(m.value()); event=str(UUID(data['eventId']))
            with psycopg.connect(s.database_url) as db:
                db.execute('DELETE FROM ai_documents WHERE event_id=%s',(event,))
            c.commit(message=m,asynchronous=False)
    finally: c.close()
if __name__=='__main__': main()
