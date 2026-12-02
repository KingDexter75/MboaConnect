# MboaConnect — Plan d’implémentation des interfaces (Superdesign)

Project ID: `9bf05105-36b1-45b0-963b-05cfe35f4864`
Date: 2026-10-30
Périmètre: 12 interfaces fournies via les drafts Superdesign.

## 1. Sources de vérité

Les maquettes ont été récupérées depuis l’API publique :

```
GET https://api.superdesign.dev/v1/design-drafts/{draftId}/html
```

| Route | Draft | Fichier de référence |
|---|---|---|
| `/` | Landing Page - Flow Extension & Enterprise Update | `1ab957d7-3a24-4b3b-aa4c-f9f41295a84b` |
| `/inscription-talent` | Inscription Talent | `6b25286b-f440-4b9e-b50b-178ac322914d` |
| `/configuration-profil` | Configuration du Profil Talent | `9e6401fb-14f9-4dec-8e06-3444f9840dc9` |
| `/dashboard-talent` | Talent Dashboard | `dcaaa61a-912e-4039-8ff7-74d477dbd688` |
| `/emplois` | Opportunités d’Emploi | `30f2a69c-9144-4940-9f16-3f0ba8bb84ab` |
| `/dashboard-entreprise` | Dashboard Entreprise | `b3c6eafb-6dc8-4e82-8c71-5794db5bba2a` |
| `/verification-certificat` | Vérification de Certificat | `773b47e7-6cc1-45d8-a803-8631151c792d` |
| `/mobile-dashboard` | Mobile - Dashboard Talent | `93348c23-2244-4b83-9f69-292c36e2f8d2` |
| `/mobile-messages` | Mobile Messages | `a81abfc4-3505-48da-aab9-39ea9083b049` |
| `/mobile-emplois` | Mobile - Recherche d’Emplois | `3f4b2504-25e9-4827-a6d1-88e4c2390552` |
| `/aide-faq` | Aide & FAQ | `5e87e000-34d2-4215-a91d-2c0b8e059f63` |
| `/tarifs` | Tarifs & Plans | `83c0d6c4-c9a6-4dac-8c04-bd8f485e9c97` |

Les drafts utilisent : Tailwind (CDN dans le draft), daisyUI 4.4.19, `iconify-icon`, Google Fonts **Outfit** + **Plus Jakarta Sans**.
Le projet charge déjà ces fonts et daisyUI dans `frontend/app/layout.tsx`, et centralise les utilitaires dans `frontend/app/globals.css`.

## 2. Audit de l’existant

| Page | État | Écart principal |
|---|---|---|
| `/` | **Conforme (Phase 1)** | Contenu, nav et footer restaurés depuis le draft (Risque de Fraude / Accessibilité / Talents Invisibles, footer 4 colonnes). |
| `/inscription-talent` | Markup conforme | Aucune interactivité : sélection de compte, validation e-mail, force du mot de passe, affichage mot de passe, submit. |
| `/configuration-profil` | Markup conforme | Formulaire 100 % statique : upload photo, ajout/suppression diplôme, compétences, QR, progression, sauvegarde. |
| `/dashboard-talent` | Conforme | Données statiques ; vérifier les cartes de stats et la navigation mobile. |
| `/emplois` | Conforme | Filtres, tri, pagination et boutons Postuler/Déjà postulé statiques. |
| `/dashboard-entreprise` | Conforme | Tableau des offres et actions statiques. |
| `/verification-certificat` | Markup conforme | Bouton Vérifier, upload, PDF, partage et contact non fonctionnels. |
| `/mobile-dashboard` | Conforme | Statistiques statiques ; bottom nav dupliquée. |
| `/mobile-messages` | Conforme | Onglets, filtres, « Tout marquer comme lu » statiques. |
| `/mobile-emplois` | Conforme | Filtres, favoris, Postuler, « Charger plus » statiques. |
| `/aide-faq` | Conforme | Recherche, catégories et accordéon FAQ statiques. |
| `/tarifs` | Conforme | Accordéon FAQ statique ; tableau comparatif statique. |

Conclusion : l’essentiel du markup est déjà conforme. Le travail se concentre sur (1) la remise en conformité de la landing page, (2) l’extraction des composants partagés, (3) l’interactivité réelle, (4) la préparation de l’intégration API.

## 3. Décisions arrêtées

1. **Landing page** : le draft `1ab957…` est la source de vérité. Le copy, la nav et le footer du draft ont été restaurés (Phase 1 terminée). La réécriture issue du prompt précédent est abandonnée.
2. **Navigation** : la nav globale suit le draft : `La Solution`, `Fonctionnalités`, `Vérifier`, `Témoignages`, `S’inscrire`, `Connexion`, `Démarrer`.
3. **Footer** : 4 colonnes du draft (marque + Plateforme + Société + Légal). La colonne « Ressources » a été retirée.
4. **Images distantes** : conserver `<img>` pour l’instant (warnings ESLint documentés). Migration vers `next/image` + `remotePatterns` en Phase 4 si nécessaire.
5. **daisyUI** : conserver le CDN tant que les classes `.btn` maison restent la référence ; ne pas mélanger les deux systèmes sur un même composant.

## 4. Fondations design (Phase 0)

### 4.1 Tokens et styles

- Conserver la palette : `slate-50/900`, `blue-600`, accents `green-600`, `red-600`, `orange-400`.
- Rayons : `rounded-xl`, `rounded-2xl`, `rounded-3xl`, `rounded-[2.5rem]`, `rounded-[3rem]`.
- Ombres : `shadow-sm`, `shadow-lg`, `shadow-xl`, `shadow-blue-200`, `shadow-blue-900/40`.
- Fond : `.bg-mesh` sur les pages publiques.
- Utilitaires à garder centralisés dans `globals.css` : `.btn*`, `.card-blur`, `.animate-float`, `.form-card`, `.glass-card`, `.pricing-card`, `.faq-accordion`, `.scanner-frame`, `.scanner-line`, `.custom-scrollbar`, `.sidebar-active`, `.step-active`, `.active-tab-indicator`, `.job-card-shadow`.

### 4.2 Composants partagés à créer / consolider

| Composant | Emplacement | Rôle |
|---|---|---|
| `PublicNav` | `components/PublicNav.tsx` | Nav marketing, active state, menu mobile. Aligner les liens sur la décision §3.2. |
| `PublicFooter` | `components/PublicFooter.tsx` | Footer navy 4/5 colonnes, réseaux, bas de page. |
| `TalentSidebar` | `components/TalentSidebar.tsx` | Sidebar dashboard talent (déjà créée). |
| `EmployerSidebar` | `components/EmployerSidebar.tsx` | Sidebar dashboard entreprise (déjà créée). |
| `MobileBottomNav` | `components/mobile/MobileBottomNav.tsx` | **À créer** : bottom nav commune aux 3 pages mobile (Home/Jobs/Messages/Profil + badge). |
| `DashboardShell` | `components/dashboard/DashboardShell.tsx` | **À créer** : wrapper sidebar + topbar + contenu + bottom nav mobile. |
| `StatCard` | `components/ui/StatCard.tsx` | Cartes de statistiques (icône, valeur, libellé, tendance). |
| `SectionHeading` | `components/ui/SectionHeading.tsx` | Sur-titre bleu + titre + sous-titre centré. |
| `TrustBadge` | `components/ui/TrustBadge.tsx` | Score de confiance / entreprise vérifiée / talent vérifié. |
| `ProgressBar` | `components/ui/ProgressBar.tsx` | Complétion de profil et force du mot de passe. |
| `QRBadge` | `components/ui/QRBadge.tsx` | Bloc QR (diplôme vérifié / badge de confiance). |
| `JobCard` | `components/jobs/JobCard.tsx` | Carte offre desktop + variante mobile. |
| `TalentCard` | `components/talent/TalentCard.tsx` | Carte talent (dashboard entreprise / annuaire). |
| `EmptyState` | `components/ui/EmptyState.tsx` | États vides filtres/recherches. |

### 4.3 Données typées et mock

- Créer `types/domain.ts` : `Talent`, `Employer`, `Job`, `Application`, `Diploma`, `Skill`, `Message`, `Notification`, `Plan`.
- Créer `lib/mock-data.ts` avec les données exactes des drafts (Samuel Ebongue, Nathalie Mvondo, Amadou Diallo, Microsoft Cameroun, Orange Cameroun, etc.).
- Les pages serveur importent les mocks ; les composants interactifs reçoivent les données en props.

## 5. Plan par interface

### 5.1 `/` — Landing page

Sections du draft, dans l’ordre :

1. Nav : logo + `La Solution`, `Fonctionnalités`, `Vérifier`, `Témoignages`, `S’inscrire` + `Connexion`, `Démarrer`.
2. Hero : badge « La révolution numérique… », H1 « Instaurez la Confiance, Validez vos Talents. », paragraphe, CTAs `Je suis un Talent` / `Je suis une Entreprise`, avatars `+500`, portrait Unsplash, carte `Certification / Diplôme Vérifié` + carte `Top Profil` 5 étoiles.
3. `#solution` : `Pourquoi MboaConnect ?` + 3 cartes :
   - `Le Risque de Fraude` (rouge, `alert-triangle`)
   - `L’Accessibilité` (bleu, `signal-high`)
   - `Talents Invisibles` (vert, `users-2`)
4. `#features` : badge `Technologie de Pointe`, H2 système intégré, 3 points (`Identité Numérique Unifiée`, `Vérification Automatisée`, `Mise à jour en Temps Réel`) + grille 2×2 (`Base de Confiance`, `Recherche IA`, `Multi-canal`, `Dashboard`).
5. `#cta` : carte bleue `Démarrer mon profil` ; carte navy `Créer un compte Entreprise`.
6. `#testimonials` : `Ils nous font déjà confiance`, 2 cartes (Samuel E. / Mme Marie-Claire T.), fond `bg-slate-50`.
7. Footer 4 colonnes, copyright 2024, logos WhatsApp/Play.

Tâches :
- Restaurer le copy et la structure du draft dans `app/page.tsx`.
- Réutiliser `PublicNav` / `PublicFooter` (après alignement §3.2/3.3).
- Extraire les cartes de features et témoignages en tableaux de données locaux.
- Conserver `animate-float`, `card-blur`, `bg-mesh`.
- Vérifier les ancres `#solution`, `#features`, `#testimonials`, `#cta`.

### 5.2 `/inscription-talent`

- Étape 1/3 : `Type de Compte` (Talent / Artisan), formulaire e-mail, téléphone, mot de passe, force, confirmation, CGU, `Suivant`, Google/LinkedIn, encart `Sécurité Garantie`.
- Convertir la page en serveur + composant client `InscriptionTalentForm`.
- État : `accountType`, `email`, `phone`, `password`, `showPassword`, `acceptTerms`, `errors`, `loading`.
- Validation : e-mail regex, téléphone CM, mot de passe ≥ 8 avec majuscule, CGU obligatoires.
- Indicateur de force 3 segments (faible/moyenne/forte) comme le script du draft.
- Submit : spinner `Chargement…`, puis `router.push("/configuration-profil")` (ou API plus tard).
- Ajouter `aria-invalid`, `aria-describedby`, labels explicites.

### 5.3 `/configuration-profil`

- En-tête : progression 45 %, étape 2/5, onglets Compte/Éducation/Compétences/Expérience/Photo.
- Photo : aperçu, `Prendre une photo`, `Supprimer`.
- Parcours académique : carte diplôme vérifié, formulaire d’ajout (établissement, niveau, domaine, année, upload PDF/JPG/PNG), `Enregistrer`.
- Compétences : tags, ajout/suppression, badges vérifiés.
- Badge de confiance : QR, `Générer mon code (70 % requis)`.
- Actions : `Sauvegarder pour plus tard`, `Retour`, `Continuer` + toast `Progression sauvegardée`.
- Implémentation : `ConfigurationProfilForm` client ; état local par section ; calcul de progression ; upload via `URL.createObjectURL` en attendant l’API ; persistance `localStorage` (`mboaconnect.profile.draft`).
- Désactiver la génération QR tant que la progression < 70 %.

### 5.4 `/dashboard-talent`

- Sidebar : Dashboard, Offres d’Emploi, Candidatures, Messages (badge 3), Mon Profil, section Certification (`Vérifier mes Diplômes`), Paramètres, Déconnexion.
- Header : `Bonjour, Samuel 👋`, sous-titre, notifications.
- Stats : 128 vues, 4.8/5, 14 candidatures, 3 messages.
- Complétion profil (85 %) avec jalons Identité/Diplômes/Expérience/Projets.
- Certifications vérifiées (Diplôme d’Ingénieur, AWS Cloud) avec source et date.
- Opportunités recommandées (2 cartes, score 98 % et 92 %, `Postuler`, `Voir toutes les offres`).
- Compétences (3 tags avec recommandations), activité récente (3 entrées).
- Extraire `TalentSidebar` + `MobileBottomNav` ; données via `lib/mock-data.ts`.

### 5.5 `/emplois`

- Colonne filtres : toggle `Matching de compétences`, types de contrat, localisation, salaire, `Effacer`.
- Encart complétion profil 85 %.
- En-tête résultats + tri `Plus récents`.
- 3 cartes : Ingénieur Cloud Azure (Microsoft, vérifiée, confiance 98 %, 450k–700k), Comptable Senior (Cabinet Audit Afric, 85 %, 25k–40k/jour, `Déjà postulé`), Chef de Projet Digital (Orange, top employeur, 99 %, 100k–150k).
- Pagination 1/2/3.
- Implémentation : `EmploisClient` avec état filtres/tri/page, `useMemo` pour la liste, `appliedJobIds` en `Set`, boutons accessibles.

### 5.6 `/dashboard-entreprise`

- Sidebar : Tableau de bord, Trouver des Talents, Offres d’emploi, Candidatures (+12), Vérifier Diplôme, Statistiques, Matching Pro, Équipe, Paramètres, Déconnexion.
- Header entreprise Orange Cameroun / compte pro.
- Stats : 08 postes ouverts, 1 240 talents vérifiés, 42 recrutements, 98 % score de confiance.
- `Talents Recommandés` : 3 cartes (Samuel, Nathalie, Amadou) avec badge vérifié, note/avis, skills, localisation, diplôme, `Voir Profil`, `Message`.
- `Offres d’emploi Actives` : tableau poste / statut / candidats / date + `Gérer les offres`.
- Encart urgence : `Lancer Matching Pro`.
- Extraire `TalentCard`, `StatCard`, `TrustBadge` ; données mock.

### 5.7 `/verification-certificat`

- Gauche : `Scanner de Confiance` (cadre scan, upload, caméra, `Vérifier maintenant`), `Comment ça marche ?`.
- Droite : résultat vérifié Samuel Eto’o Mbarga (avatar, score), diplômes (Master Génie Logiciel, AWS), compétences validées, parcours (Lead Security Engineer, Full-stack Developer), actions `Contacter Samuel`, `Rapport de Vérification (PDF)`, partage, note de confiance.
- Implémentation : `VerificationClient` ; état `uploadedFile`, `verifying`, `verified` ; simulation 1,5 s ; aperçu image ; `window.print()` ou génération PDF later ; `navigator.share` avec fallback copie de lien.

### 5.8 Pages mobile

- `/mobile-dashboard` : header profil vérifié, complétion, stats (vues, score, candidatures), diplômes vérifiés, matches (98 %, 92 %), bottom nav.
- `/mobile-messages` : titre, onglets Tout/Jobs/Entreprises/Système, filtres, liste (Orange, Alertes Jobs, Support, Nathalie), `Tout marquer comme lu`, bottom nav avec badge.
- `/mobile-emplois` : recherche, chips Tous/CDI/Freelance/Stage/CDD, `42 opportunités`, cartes (Microsoft, Orange, CEBIT), `Postuler maintenant`, `Chargement de plus d’offres`, bottom nav.
- Tâches : extraire `MobileBottomNav`, `MobileHeader` ; ajouter états onglets/filtres/favoris/apply/load-more ; conserver les largeurs mobiles `max-w-md mx-auto`.

### 5.9 `/aide-faq`

- Hero : `Besoin d’Aide ?`, recherche, sujets populaires (`Vérification QR`, `Récupération compte`, `Matching emploi`).
- Catégories : Général, Mon Compte, Vérification, Emplois, Entreprises, Sécurité & Vie Privée.
- Guide rapide.
- FAQ accordéon : vérification diplôme, sécurité des données, matching, dashboard entreprise.
- Cartes contact : chat (temps de réponse 5 min), ticket (`support@mboaconnect.cm`), communauté/webinaires.
- Implémentation : `AideFaqClient` ; état `search`, `category`, `openFaq` ; filtrage + accordéon accessible (`aria-expanded`, `aria-controls`).

### 5.10 `/tarifs`

- Hero `Des solutions adaptées à vos ambitions`.
- 2 cartes : Talent Gratuit (0 FCFA « toujours ») et Pro Entreprise (« Contactez-nous », recommandé).
- Tableau comparatif (vérification, scan QR, annuaire, candidatures, matching IA, support).
- Témoignage RH.
- FAQ paiement (accordéon).
- Implémentation : `TarifsClient` pour l’accordéon et éventuellement un toggle mensuel/annuel si ajouté ; conserver `pricing-card`.

## 6. Phasage

### Phase 0 — Fondations (0,5–1 j)
- Créer les composants UI listés §4.2 et `types/domain.ts` + `lib/mock-data.ts`.
- Vérifier les tokens `globals.css` et supprimer les classes dupliquées restantes.
- Décider §3.1–3.5.

### Phase 1 — Parité statique (1–1,5 j)
- [x] Restaurer la landing page selon le draft (`app/page.tsx`).
- [x] Aligner `PublicNav` et `PublicFooter` (nav 5 liens + Connexion/Démarrer, footer 4 colonnes).
- [ ] Extraire `MobileBottomNav` et l’utiliser sur les 3 pages mobile.
- [ ] Vérifier chaque route sur 360 / 768 / 1024 / 1440 px.

### Phase 2 — Interactivité (2–3 j)
- `InscriptionTalentForm`, `ConfigurationProfilForm`, `VerificationClient`.
- `EmploisClient`, `AideFaqClient`, `TarifsClient`.
- Interactions mobile (onglets, filtres, favoris, apply, load more).
- Actions dashboard (Postuler, Message, Gérer les offres).

### Phase 3 — Données et API (à planifier)
- Le backend actuel n’expose que `GET /api/message` (`backend/main.py`).
- Définir les endpoints : auth, profils, diplômes, offres, candidatures, messages, notifications, matching.
- Créer `lib/api.ts` et remplacer progressivement les mocks.
- Auth/session et guards sur `/dashboard-*`, `/configuration-profil`, `/mobile-*`.

### Phase 4 — Qualité (0,5 j)
- `npm run lint` : 0 erreur ; traiter ou documenter les warnings `<img>`.
- `npx tsc --noEmit` et `npm run build`.
- A11y : labels, `aria-*`, focus visible, navigation clavier, `prefers-reduced-motion` pour `animate-float`.
- Performance : images, composants client limités au strict nécessaire, pas de re-render global.

## 7. Critères d’acceptation

- Les 12 routes correspondent visuellement aux drafts sur desktop et mobile.
- Toutes les pages publiques utilisent `PublicNav` / `PublicFooter`.
- Les 3 pages mobile utilisent le même `MobileBottomNav`.
- Les formulaires valident et guident l’utilisateur (messages d’erreur, états loading, disabled).
- Les filtres, onglets, accordéons et boutons Postuler ont un comportement réel.
- Aucun `data-sd-id`, aucun `<style dangerouslySetInnerHTML>` dans le code final.
- `npm run lint`, `npx tsc --noEmit`, `npm run build` passent.
- Les accents français sont corrects en UTF-8 (pas de mojibake).

## 8. Risques

| Risque | Mitigation |
|---|---|
| Conflit de copy sur la landing | Trancher §3.1 avant d’implémenter ; le draft reste la référence par défaut. |
| `iconify-icon` non hydraté | Garder le script `beforeInteractive` du layout ; ne pas utiliser d’icônes dans des composants purement serveur critiques. |
| daisyUI CDN vs classes maison | Décider §3.5 ; éviter de mélanger `btn` daisyUI et `.btn` custom sur un même bouton. |
| Images distantes | Utiliser `next/image` + `remotePatterns` ou conserver `<img>` avec `alt`. |
| Pages serveur + interactivité | Garder `metadata` côté serveur et isoler l’interactivité dans des composants `"use client"`. |
| Backend incomplet | Rester sur des mocks typés jusqu’à la définition des endpoints. |
