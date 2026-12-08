# Technologies Web

Travaux pratiques et études de cas — AU 2026-2027.

| Projet | Description |
|---|---|
| [GestionCabinetMedical](GestionCabinetMedical/) | Étude de cas Django 5.2 : gestion des rendez-vous d'un cabinet médical. Comprend le Back-Office (Django Admin), le Front-Office et le CRUD avec des vues génériques. |

## Démarrage rapide

```bash
cd GestionCabinetMedical
python3.12 -m venv env
source env/bin/activate            # Windows : env\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py init_cabinet --demo
python manage.py createsuperuser
python manage.py runserver
```

Le détail des étapes se trouve dans [GestionCabinetMedical/README.md](GestionCabinetMedical/README.md).
