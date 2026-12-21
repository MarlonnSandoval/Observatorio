"""Catálogo metodológico del ONP."""
TITULO = 'Vigilancia Estratégica ONP'
NOMBRES = ['Delimitación y diseño del monitoreo', 'Búsqueda y captación de información', 'Inteligencia y sistema de alertas', 'Toma de decisión y respuesta institucional']
ETAPAS = [
 [('Recuperar insumos existentes','/{territorio}/diseno'),('Reconstruir la secuencia lógica del escenario','/{territorio}/diseno'),('Identificar hechos precursores observables y potenciales','/{territorio}/diseno')],
 [('Definir indicador/proxy, fuente, periodicidad y umbral o criterio de evidencia','/{territorio}/diseno'),('Diseñar la estrategia de búsqueda','/{territorio}/perfiles/{hecho_id}'),('Captar y registrar evidencia','/buscar'),('Valorar calidad y confianza','/{territorio}/evidencias'),('Escaneo del horizonte (complementario)','/{territorio}/senales')],
 [('Determinar el estado de los hechos precursores','/{territorio}/valoraciones/{hecho_id}'),('Integrar señales y estimar la situación del escenario','/{territorio}/escenarios/{escenario_id}/resultados'),('Integrar y comunicar la alerta','/{territorio}/escenarios/{escenario_id}/alertas')],
 [('Analizar la alerta y revisar el escenario',None),('Definir la respuesta institucional',None),('Retroalimentar y actualizar el sistema de vigilancia',None)]]
FASES = [{'id':f'F{i}', 'numero':i,'nombre':nombre,'pasos':[{'id':f'F{i}E{j}','numero':j if not (i==2 and j==5) else None,'nombre':n,'modo':'MANUAL' if i==4 else 'SEMIAUTOMATIZADO','endpoint':e} for j,(n,e) in enumerate(ETAPAS[i-1],1)]} for i,nombre in enumerate(NOMBRES,1)]
def etiqueta(i):
    return f'Fase {i}: {NOMBRES[i-1]}'
