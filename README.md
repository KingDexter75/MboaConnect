# MboaConnect

Plateforme camerounaise de confiance numérique dédiée à l'emploi. MboaConnect permet aux talents de construire une identité professionnelle vérifiée et aux entreprises de recruter des profils qualifiés, avec vérification des diplômes et matching intelligent.

## Architecture

- **Frontend**: Next.js 15 (App Router) + TypeScript + Tailwind CSS + DaisyUI
- **Backend**: FastAPI (Python 3.11) + SQLAlchemy + PostgreSQL
- **Temps réel**: Socket.IO
- **Cache/Queue**: Redis + Celery
- **Stockage**: Supabase Storage
- **Paiements**: Notch Pay (Mobile Money)
- **Notifications**: Infobip (SMS + WhatsApp Business)
- **Vérification**: Cryptographie SHA-256 + QR Codes

## Démarrage rapide

### Avec Docker (Recommandé)

```bash
cd docker
docker-compose up --build
```

L'application sera accessible sur:
- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- API Documentation: http://localhost:8000/docs

### Développement local

#### Backend
```bash
cd backend
poetry install
cp .env.example .env
alembic upgrade head
python run.py
```

#### Frontend
```bash
cd frontend
npm install
npm run dev
```

## Fonctionnalités

### Pour les Talents
- ✅ Inscription et authentification
- ✅ Création de profil professionnel vérifié
- ✅ Recherche d'offres d'emploi
- ✅ Candidature aux offres
- ✅ Messagerie avec recruteurs
- ✅ Vérification de diplômes/certificats
- ✅ Tableau de bord personnalisé

### Pour les Entreprises
- ✅ Gestion du profil entreprise
- ✅ Publication d'offres d'emploi
- ✅ Sourcing de talents vérifiés
- ✅ Pipeline de candidatures
- ✅ Matching intelligent
- ✅ Gestion d'équipe
- ✅ Statistiques et analytics
- ✅ Abonnements Pro

### Fonctionnalités avancées
- ✅ Vérification cryptographique des diplômes
- ✅ Paiements Mobile Money (Notch Pay)
- ✅ Notifications multicanales (Email, SMS, WhatsApp)
- ✅ Messagerie temps réel
- ✅ PWA pour mobile
- ✅ API REST complète

## Structure

Voir [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) pour plus de détails.

## Statut

En développement - Migration du prototype statique vers une application full-stack fonctionnelle.
