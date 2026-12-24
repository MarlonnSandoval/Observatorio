"""Catalogo metodologico del ONP. Se conserva la clave pasos por compatibilidad."""
TITULO = 'Vigilancia Estratégica ONP'
NOMBRES = ['Delimitación y diseño del monitoreo', 'Búsqueda y captación de información', 'Inteligencia y sistema de alertas', 'Toma de decisión y respuesta institucional']
ETAPAS = [
 [('Recuperar los insumos existentes','/{territorio}/diseno'),('Reconstruir la secuencia lógica del escenario','/{territorio}/diseno'),('Identificar hechos precursores observables y potenciales','/{territorio}/diseno')],
 [('Identificar y validar indicadores, fuentes, periodicidad y umbrales a partir de la búsqueda inicial','/{territorio}/diseno'),('Diseñar y configurar la estrategia de búsqueda','/{territorio}/perfiles/{hecho_id}'),('Captar, registrar y valorar la evidencia','/{territorio}/evidencias'),('Escaneo del horizonte','/{territorio}/senales')],
 [('Determinar el estado de los hechos precursores','/{territorio}/valoraciones/{hecho_id}'),('Integrar las señales y estimar la situación del escenario','/{territorio}/escenarios/{escenario_id}/resultados'),('Integrar y comunicar la alerta','/{territorio}/escenarios/{escenario_id}/alertas')],
 [('Analizar la alerta y revisar el escenario',None),('Definir la respuesta institucional',None),('Retroalimentar y actualizar el sistema de vigilancia',None)]]
FASES = [{'id':f'F{i}', 'numero':i,'nombre':nombre,'pasos':[{'id':f'F{i}E{j}','numero':None if i==2 and j==4 else j,'nombre':n,'modo':'MANUAL' if i==4 else 'SEMIAUTOMATIZADO','endpoint':e} for j,(n,e) in enumerate(ETAPAS[i-1],1)]} for i,nombre in enumerate(NOMBRES,1)]
FASES[1]['pasos'][0]['pasos'] = [{'numero':1,'nombre':'Recuperar antecedentes y fuentes ya utilizadas'}]
FASES[1]['pasos'][1]['pasos'] = [{'numero':i,'nombre':n} for i,n in enumerate(['Configurar la consulta en el ONP','Ejecutar la búsqueda dirigida de prueba desde el ONP','Verificar y ajustar la consulta configurada'],1)]
FASES[1]['pasos'][3]['complementaria'] = True

def etiqueta(i):
    return f'Fase {i}: {NOMBRES[i-1]}'
