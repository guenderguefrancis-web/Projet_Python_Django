/* Confort sur téléphone : bouton « Afficher / Masquer » sur les champs de mot de passe.
   Amélioration progressive : sans JavaScript, les champs restent des champs de mot de passe normaux. */
(function () {
  "use strict";
  document.querySelectorAll('input[type="password"]').forEach(function (champ) {
    if (champ.closest(".champ-mdp")) { return; }
    var groupe = document.createElement("div");
    groupe.className = "input-group champ-mdp";
    champ.parentNode.insertBefore(groupe, champ);
    groupe.appendChild(champ);
    var bouton = document.createElement("button");
    bouton.type = "button";
    bouton.className = "btn btn-outline-secondary";
    bouton.textContent = "Afficher";
    bouton.setAttribute("aria-label", "Afficher le mot de passe");
    bouton.setAttribute("aria-pressed", "false");
    bouton.addEventListener("click", function () {
      var visible = champ.type === "password";
      champ.type = visible ? "text" : "password";
      bouton.textContent = visible ? "Masquer" : "Afficher";
      bouton.setAttribute("aria-label", visible ? "Masquer le mot de passe" : "Afficher le mot de passe");
      bouton.setAttribute("aria-pressed", visible ? "true" : "false");
    });
    groupe.appendChild(bouton);
    // Le formulaire envoyé ne doit jamais contenir un mot de passe resté en clair dans l'historique du navigateur
    if (champ.form) {
      champ.form.addEventListener("submit", function () { champ.type = "password"; });
    }
  });
})();
