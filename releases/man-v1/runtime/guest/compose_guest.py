"""Local integration candidate; the caller supplies the GuestTrial."""
from public_world import wrap_guest
from public_collections import wrap_collections
from public_projects import wrap_projects
from public_passports import wrap_passports
from public_reviews import wrap_reviews
from public_memory import wrap_memory

def compose_guest(trial):
    return wrap_memory(trial, wrap_reviews(trial, wrap_passports(trial,
        wrap_projects(trial, wrap_collections(trial, wrap_guest(trial))))))
