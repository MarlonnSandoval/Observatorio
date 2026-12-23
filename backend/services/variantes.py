"""Variantes acotadas para fuentes abiertas y exploracion temprana."""
from services.relevancia import tokens

SITIOS_SALUD = ('promedmail.org','cidrap.umn.edu','theconversation.com','who.int','paho.org')
SITIOS_GENERALES = ('weforum.org','rand.org','brookings.edu','csis.org','technologyreview.com','theconversation.com')
SITIOS_PRENSA = ('andina.pe','rpp.pe','gestion.pe','elcomercio.pe','bbc.com','reuters.com','apnews.com')

def variantes(q, ctx, plan):
    if not ctx:
        return [q]
    texto = set(tokens(ctx.get('descripcion','')+' '+ctx.get('indicador','')))
    if texto & {'irag','respiratorio','respiratorios','respiratoria','respiratorias'}:
        lugar = ctx.get('territorio','')
        return list(dict.fromkeys([q, f'IRAG {lugar}', 'virus respiratorios Peru', 'respiratory disease outbreak Peru']))
    return list(dict.fromkeys([q, plan['territorial'], plan['pais'], plan['global_']]))
