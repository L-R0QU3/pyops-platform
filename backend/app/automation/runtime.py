from app.monitoring.registry import RunningRegistry

# Tareas en ejecución EN ESTE proceso (evita solapar manual + programada; entre procesos manda el arrendamiento en BD).
running_tasks = RunningRegistry()
