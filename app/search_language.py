"""Small multilingual lexical expansion; semantic retrieval remains model-based."""
import re
import unicodedata
GROUPS=(('wedding','marriage','vyah','viah','shaadi','shadi','शादी','विवाह','ਵਿਆਹ'),('birthday','janamdin','जन्मदिन','ਜਨਮਦਿਨ'),('party','celebration','पार्टी','ਜਸ਼ਨ','ਪਾਰਟੀ'),('anniversary','सालगिरह','ਵਰ੍ਹੇਗੰਢ'))
def lexical_query(query):
    query=unicodedata.normalize('NFC',query).casefold()
    terms=[query]
    for group in GROUPS:
        if any(re.search(r'(?<!\w)'+re.escape(word)+r'(?!\w)',query) for word in group):
            terms.extend(group)
    return ' OR '.join('"'+term.replace('"','')+'"' for term in dict.fromkeys(terms) if term.strip())
