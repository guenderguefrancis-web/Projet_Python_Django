# Modèle de données (MCD / MLD)

Les diagrammes ci-dessous sont en Mermaid (affichés automatiquement par GitHub).

## MCD (vue conceptuelle)

```mermaid
erDiagram
    UTILISATEUR ||--o{ INSCRIPTION : "est inscrit"
    ELECTION ||--o{ INSCRIPTION : "a pour électeurs"
    ELECTION ||--o{ CANDIDATURE : "reçoit"
    UTILISATEUR ||--o{ CANDIDATURE : "dirige"
    CANDIDATURE ||--o| PROGRAMME : "présente"
    ELECTION ||--o{ BULLETIN : "contient"
    CANDIDATURE |o--o{ BULLETIN : "reçoit une voix (vide = blanc)"
    UTILISATEUR |o--o{ JOURNAL_ACTION : "effectue"
```

Le vote est secret : **BULLETIN n'est pas relié à UTILISATEUR**. Seule INSCRIPTION retient *qu'*un électeur a voté.

## MLD (tables)

```mermaid
erDiagram
    comptes_utilisateur {
        int id PK
        string matricule UK
        string nom
        string email UK
        string filiere "nullable"
        string role "ETUDIANT / DIRECTEUR / ADMIN"
        bool doit_changer_mot_de_passe "nouveau"
        bool is_active
        bool is_staff
        string password
        datetime last_login
    }
    elections_election {
        int id PK
        string titre UK
        string annee_universitaire
        date date_campagne
        datetime debut_vote
        datetime fin_vote
        string statut "PREPARATION..RESULTATS"
    }
    elections_inscriptionelectorale {
        int id PK
        int election_id FK
        int electeur_inscrit_id FK
        bool indicateur_a_vote
    }
    campagnes_candidature {
        int id PK
        int election_id FK
        string nom_liste
        string slogan
        text membres "ajouté"
        string logo
        int directeur_campagne_id FK
        string statut
    }
    campagnes_programme {
        int id PK
        int candidature_id FK,UK
        text resume
        text axes
        string document_pdf
        string statut
        text commentaire_admin "ajouté"
    }
    vote_bulletin {
        uuid id PK
        int election_id FK
        int candidature_id FK "NULL = vote blanc"
    }
    elections_journalaction {
        int id PK
        datetime date
        int auteur_id FK "NULL si compte supprimé"
        string action
        string detail
    }
    comptes_utilisateur ||--o{ elections_inscriptionelectorale : ""
    elections_election ||--o{ elections_inscriptionelectorale : ""
    elections_election ||--o{ campagnes_candidature : ""
    comptes_utilisateur ||--o{ campagnes_candidature : "directeur"
    campagnes_candidature ||--o| campagnes_programme : ""
    elections_election ||--o{ vote_bulletin : ""
    campagnes_candidature |o--o{ vote_bulletin : ""
    comptes_utilisateur |o--o{ elections_journalaction : ""
```

## Contraintes d'intégrité importantes

- `InscriptionElectorale` : un électeur n'est inscrit qu'une fois par élection (unicité `election` + `electeur_inscrit`).
- `Candidature` : nom de liste unique par élection ; un directeur ne dirige qu'une liste par élection.
- `Bulletin` : clé primaire UUID, aucun champ identifiant l'électeur ; index `(election, candidature)`.
- Enregistrement du vote : une seule transaction qui marque l'électeur « a voté » (mise à jour conditionnelle `indicateur_a_vote = False`) **et** crée le bulletin. Si l'une des deux étapes échoue, rien n'est enregistré ; deux clics simultanés ne produisent qu'un bulletin.
- `JournalAction` : n'enregistre jamais de mot de passe, de choix de vote ni d'heure de vote.

## Changements par rapport à la version précédente du MCD

| Élément | Table |
|---|---|
| `membres` | `campagnes_candidature` |
| `commentaire_admin` | `campagnes_programme` |
| `doit_changer_mot_de_passe` | `comptes_utilisateur` |
| nouvelle table `JournalAction` | `elections_journalaction` |
