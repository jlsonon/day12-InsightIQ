# Gunicorn configuration
import multiprocessing

workers = int(multiprocessing.cpu_count() * 2) or 2
threads = 2
bind = "0.0.0.0:5000"
worker_class = "gthread"
loglevel = "info"
timeout = 120
