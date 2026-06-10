from flask import Flask, render_template, request, redirect, url_for, session
from pymongo import MongoClient
import random
import os
from dotenv import load_dotenv
load_dotenv()
MONGO_URI = os.environ.get("MONGO_URI")
app = Flask(__name__)
app.secret_key = "cle_secrete_higher_lower"
client = MongoClient(MONGO_URI)

db               = client["HigherLowerDT"]
collection_jeux  = db["HigherLowerCN"]
collection_users = db["users"]


# Home Page - direct 2 jeux aléatoires - jeu commence
@app.route("/")
def index():
    # Récup tous les jeux MongoDB dans une collec
    tous_les_jeux = list(collection_jeux.find())

    # Si base vide, affichage de la même page
    if len(tous_les_jeux) < 2:
        return render_template("index.html", jeu1=None, jeu2=None, score=session.get("score", 0))

    # random.sample choisit 2 éléments différents au hasard dans la liste (pouvant être les mêmes 2 fois d'affilée)
    deux_jeux = random.sample(tous_les_jeux, 2)
    jeu1 = deux_jeux[0]
    jeu2 = deux_jeux[1]

    # Convert ObjectId MongoDB string pour envoyer dans formulaire
    jeu1["_id"] = str(jeu1["_id"])
    jeu2["_id"] = str(jeu2["_id"])

    score_actuel = session.get("score", 0)

    return render_template("index.html", jeu1=jeu1, jeu2=jeu2, score=score_actuel)

# Vérif choix joueur
@app.route("/choisir", methods=["POST"])
def choisir():
    # Récup données HTML
    id_choix     = request.form.get("id_choix")
    joueurs_jeu1 = int(request.form.get("joueurs_jeu1"))
    joueurs_jeu2 = int(request.form.get("joueurs_jeu2"))
    id_jeu1      = request.form.get("id_jeu1")
    id_jeu2      = request.form.get("id_jeu2")

    # Déter jeu ayant le plus de joueurs
    # Égalité = les deux sont bonne rép
    if joueurs_jeu1 >= joueurs_jeu2:
        id_gagnant = id_jeu1
    else:
        id_gagnant = id_jeu2

    if id_choix == id_gagnant:
        session["score"] = session.get("score", 0) + 1
        return redirect(url_for("index"))
    else:
        # Mauvaise rép : scorefinal + gameover
        score_final = session.get("score", 0)
        session["score_final"] = score_final
        session["score"] = 0
        return redirect(url_for("game_over"))


# Gameover
@app.route("/game_over")
def game_over():
    score_final          = session.get("score_final", 0)
    utilisateur_connecte = session.get("pseudo", None)
    return render_template("game_over.html", score=score_final, pseudo=utilisateur_connecte)


# Score (après gameover si login)
@app.route("/enregistrer_score", methods=["POST"])
def enregistrer_score():
    # non connecté -> login
    if "pseudo" not in session:
        return redirect(url_for("login"))

    pseudo      = session["pseudo"]
    score_final = session.get("score_final", 0)

    utilisateur = collection_users.find_one({"pseudo": pseudo})

    if utilisateur is not None:
        # joueur existant seulement meilleur score
        ancien_score = utilisateur.get("meilleur_score", 0)
        if score_final > ancien_score:
            collection_users.update_one(
                {"pseudo": pseudo},
                {"$set": {"meilleur_score": score_final}}
            )
    else:
        # au cas-où : insérer nom
        collection_users.insert_one({"pseudo": pseudo, "meilleur_score": score_final, "role": "user"})

    return redirect(url_for("classement"))


# Connexion
@app.route("/login", methods=["GET", "POST"])
def login():
    erreur = None

    if request.method == "POST":
        pseudo       = request.form.get("pseudo")
        mot_de_passe = request.form.get("mot_de_passe")

        utilisateur = collection_users.find_one({"pseudo": pseudo, "mot_de_passe": mot_de_passe})

        if utilisateur is not None:
            # Bonne combinaison : on stocke le pseudo et le rôle dans la session
            session["pseudo"] = pseudo
            session["role"]   = utilisateur.get("role", "user")
            return redirect(url_for("index"))
        else:
            erreur = "Pseudo ou mot de passe incorrect."

    return render_template("login.html", erreur=erreur)


# Inscription puis connex
@app.route("/signin", methods=["GET", "POST"])
def signin():
    erreur = None

    if request.method == "POST":
        pseudo       = request.form.get("pseudo")
        mot_de_passe = request.form.get("mot_de_passe")

        # Vérif champs non vides
        if not pseudo or not mot_de_passe:
            erreur = "Il faut remplir tous les champs."
        else:
            # Vérif pseudo pas pris
            existant = collection_users.find_one({"pseudo": pseudo})

            if existant is not None:
                erreur = "Ce pseudo est déjà pris, choisis-en un autre."
            else:
                # Rôle toujours user inscription 
                collection_users.insert_one({
                    "pseudo":         pseudo,
                    "mot_de_passe":   mot_de_passe,
                    "role":           "user",
                    "meilleur_score": 0
                })
                # Connect directement joueur après inscription
                session["pseudo"] = pseudo
                session["role"]   = "user"
                return redirect(url_for("index"))

    return render_template("signin.html", erreur=erreur)


# Log Out
@app.route("/deconnexion")
def deconnexion():
    # Supp toutes données de session
    session.clear()
    return redirect(url_for("index"))


# SCoreboard
@app.route("/classement")
def classement():
    tous_les_users = list(collection_users.find().sort("meilleur_score", -1))

    # Convert ObjectId string pour éviter erreur dans HTML
    for u in tous_les_users:
        u["_id"] = str(u["_id"])
    pseudo_connecte = session.get("pseudo", None)
    return render_template("classement.html", users=tous_les_users, pseudo=pseudo_connecte)


# Admin --- changement des données de jeu (joueurs)
@app.route("/admin", methods=["GET", "POST"])
def admin():
    # Admins peuvent accéder à cette page seulement
    if session.get("role") != "admin":
        return redirect(url_for("index"))

    message = None

    if request.method == "POST":
        nom_jeu          = request.form.get("nom_jeu")
        nouveaux_joueurs = request.form.get("nouveaux_joueurs")

        # Vérif valeur saisie est bien un nombre entier
        if nouveaux_joueurs.isdigit():
            nouveaux_joueurs = int(nouveaux_joueurs)
            resultat = collection_jeux.update_one(
                {"nom": nom_jeu},
                {"$set": {"joueurs": nouveaux_joueurs}}
            )
            if resultat.matched_count > 0:
                message = "Jeu mis à jour avec succès !"
            else:
                message = "Jeu introuvable."
        else:
            message = "Le nombre de joueurs doit être un nombre entier."

    # Récup des jeux pour liste
    tous_les_jeux = list(collection_jeux.find())
    for j in tous_les_jeux:
        j["_id"] = str(j["_id"])

    return render_template("admin.html", jeux=tous_les_jeux, message=message)



# LAUNCH
if __name__ == "__main__":
    app.run(host="0.0.0.0", port = int(os.environ.get("PORT", 5000)))