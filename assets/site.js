window.MboaUI = (() => {
  const linkClass = (active, key) => active === key
    ? 'text-sm font-bold text-blue-600'
    : 'text-sm font-medium text-slate-600 hover:text-blue-600 transition-colors';

  const sideLinkClass = (active, key) => active === key
    ? 'sidebar-active flex items-center gap-3 px-4 py-3 rounded-xl transition-all'
    : 'flex items-center gap-3 px-4 py-3 text-slate-600 hover:bg-slate-50 hover:text-blue-600 rounded-xl transition-all';

  const logo = `
    <a href="index.html" class="flex items-center gap-2">
      <div class="bg-blue-600 p-2 rounded-xl">
        <iconify-icon icon="lucide:shield-check" class="text-white text-2xl"></iconify-icon>
      </div>
      <span class="text-2xl font-bold tracking-tight text-blue-950">MboaConnect</span>
    </a>`;

  const publicNav = (active = '') => `
    <nav class="fixed top-0 left-0 right-0 z-50 bg-white/95 backdrop-blur-md shadow-sm border-b border-slate-100">
      <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div class="flex justify-between items-center h-20">
          ${logo}
          <div class="hidden lg:flex items-center gap-7">
            <a href="index.html#solution" class="${linkClass(active, 'solution')}">La Solution</a>
            <a href="emplois.html" class="${linkClass(active, 'emplois')}">Emplois</a>
            <a href="annuaire-talents.html" class="${linkClass(active, 'talents')}">Talents</a>
            <a href="verification-certificat.html" class="${linkClass(active, 'verification')}">Vérifier</a>
            <a href="tarifs.html" class="${linkClass(active, 'tarifs')}">Tarifs</a>
            <a href="aide-faq.html" class="${linkClass(active, 'aide')}">Aide</a>
          </div>
          <div class="hidden md:flex items-center gap-3">
            <a href="connexion.html" class="btn btn-ghost btn-sm font-semibold rounded-lg">Connexion</a>
            <a href="inscription.html" class="btn btn-primary btn-sm px-6 bg-blue-600 border-none hover:bg-blue-700 text-white rounded-lg shadow-md shadow-blue-200">S'inscrire</a>
          </div>
          <button id="mobile-menu-btn" class="md:hidden w-11 h-11 flex items-center justify-center rounded-xl bg-slate-50 text-slate-600" aria-label="Ouvrir le menu">
            <iconify-icon icon="lucide:menu" class="text-2xl"></iconify-icon>
          </button>
        </div>
        <div id="mobile-menu" class="hidden md:hidden pb-5 border-t border-slate-100 pt-4 space-y-1">
          <a href="index.html#solution" class="block px-4 py-3 rounded-xl text-sm font-semibold text-slate-600 hover:bg-slate-50">La Solution</a>
          <a href="emplois.html" class="block px-4 py-3 rounded-xl text-sm font-semibold text-slate-600 hover:bg-slate-50">Emplois</a>
          <a href="annuaire-talents.html" class="block px-4 py-3 rounded-xl text-sm font-semibold text-slate-600 hover:bg-slate-50">Talents</a>
          <a href="verification-certificat.html" class="block px-4 py-3 rounded-xl text-sm font-semibold text-slate-600 hover:bg-slate-50">Vérifier un diplôme</a>
          <a href="tarifs.html" class="block px-4 py-3 rounded-xl text-sm font-semibold text-slate-600 hover:bg-slate-50">Tarifs</a>
          <a href="aide-faq.html" class="block px-4 py-3 rounded-xl text-sm font-semibold text-slate-600 hover:bg-slate-50">Aide &amp; FAQ</a>
          <div class="grid grid-cols-2 gap-3 pt-3">
            <a href="connexion.html" class="btn btn-outline rounded-xl border-slate-200">Connexion</a>
            <a href="inscription.html" class="btn bg-blue-600 text-white border-none rounded-xl">S'inscrire</a>
          </div>
        </div>
      </div>
    </nav>`;

  const publicFooter = () => `
    <footer class="bg-slate-900 text-slate-300 pt-20 pb-10">
      <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div class="grid md:grid-cols-5 gap-10 mb-16">
          <div class="md:col-span-1 space-y-6">
            <a href="index.html" class="flex items-center gap-2">
              <div class="bg-blue-600 p-1.5 rounded-lg">
                <iconify-icon icon="lucide:shield-check" class="text-white text-xl"></iconify-icon>
              </div>
              <span class="text-xl font-bold tracking-tight text-white">MboaConnect</span>
            </a>
            <p class="text-sm text-slate-400 leading-relaxed">
              L'infrastructure de confiance numérique pour l'emploi et les services au Cameroun.
            </p>
            <div class="flex gap-4">
              <a href="https://www.facebook.com" class="hover:text-white transition-colors" aria-label="Facebook"><iconify-icon icon="lucide:facebook" class="text-xl"></iconify-icon></a>
              <a href="https://www.linkedin.com" class="hover:text-white transition-colors" aria-label="LinkedIn"><iconify-icon icon="lucide:linkedin" class="text-xl"></iconify-icon></a>
              <a href="https://twitter.com" class="hover:text-white transition-colors" aria-label="Twitter"><iconify-icon icon="lucide:twitter" class="text-xl"></iconify-icon></a>
            </div>
          </div>
          <div>
            <h6 class="text-white font-bold mb-6">Plateforme</h6>
            <ul class="space-y-4 text-sm">
              <li><a href="verification-certificat.html" class="hover:text-blue-400 transition-colors">Vérifier un Diplôme</a></li>
              <li><a href="annuaire-talents.html" class="hover:text-blue-400 transition-colors">Annuaire des Talents</a></li>
              <li><a href="emplois.html" class="hover:text-blue-400 transition-colors">Offres d'Emploi</a></li>
              <li><a href="services-pro.html" class="hover:text-blue-400 transition-colors">Services Pro</a></li>
              <li><a href="api.html" class="hover:text-blue-400 transition-colors">API &amp; Développeurs</a></li>
            </ul>
          </div>
          <div>
            <h6 class="text-white font-bold mb-6">Ressources</h6>
            <ul class="space-y-4 text-sm">
              <li><a href="tarifs.html" class="hover:text-blue-400 transition-colors">Tarifs &amp; Plans</a></li>
              <li><a href="aide-faq.html" class="hover:text-blue-400 transition-colors">Aide &amp; FAQ</a></li>
              <li><a href="guide.html" class="hover:text-blue-400 transition-colors">Guide du profil</a></li>
              <li><a href="blog.html" class="hover:text-blue-400 transition-colors">Blog</a></li>
            </ul>
          </div>
          <div>
            <h6 class="text-white font-bold mb-6">Société</h6>
            <ul class="space-y-4 text-sm">
              <li><a href="a-propos.html" class="hover:text-blue-400 transition-colors">À Propos</a></li>
              <li><a href="notre-mission.html" class="hover:text-blue-400 transition-colors">Notre Mission</a></li>
              <li><a href="contact.html" class="hover:text-blue-400 transition-colors">Contact</a></li>
              <li><a href="inscription-entreprise.html" class="hover:text-blue-400 transition-colors">Compte Entreprise</a></li>
            </ul>
          </div>
          <div>
            <h6 class="text-white font-bold mb-6">Légal</h6>
            <ul class="space-y-4 text-sm">
              <li><a href="confidentialite.html" class="hover:text-blue-400 transition-colors">Confidentialité</a></li>
              <li><a href="conditions.html" class="hover:text-blue-400 transition-colors">Conditions d'Usage</a></li>
              <li><a href="securite.html" class="hover:text-blue-400 transition-colors">Sécurité des Données</a></li>
            </ul>
          </div>
        </div>
        <div class="pt-10 border-t border-slate-800 flex flex-col md:flex-row justify-between items-center gap-6">
          <p class="text-xs text-slate-500">© 2024 MboaConnect. Tous droits réservés. Une solution adaptée aux réalités locales.</p>
          <div class="flex gap-2 items-center">
            <span class="text-xs text-slate-500 italic">Bientôt disponible sur :</span>
            <iconify-icon icon="logos:whatsapp-icon" class="text-xl"></iconify-icon>
            <iconify-icon icon="logos:google-play-icon" class="text-xl"></iconify-icon>
          </div>
        </div>
      </div>
    </footer>`;

  const sidebarLogo = `
    <a href="dashboard-talent.html" class="p-6 flex items-center gap-3">
      <div class="bg-blue-600 p-2 rounded-xl">
        <iconify-icon icon="lucide:shield-check" class="text-white text-xl"></iconify-icon>
      </div>
      <span class="text-xl font-bold tracking-tight text-blue-950">MboaConnect</span>
    </a>`;

  const talentSidebar = (active = '') => `
    ${sidebarLogo}
    <nav class="flex-1 px-4 py-4 space-y-1">
      <a href="dashboard-talent.html" class="${sideLinkClass(active, 'dashboard')}">
        <iconify-icon icon="lucide:layout-dashboard" class="text-xl"></iconify-icon><span>Dashboard</span>
      </a>
      <a href="emplois.html" class="${sideLinkClass(active, 'emplois')}">
        <iconify-icon icon="lucide:briefcase" class="text-xl"></iconify-icon><span>Offres d'Emploi</span>
      </a>
      <a href="candidatures.html" class="${sideLinkClass(active, 'candidatures')}">
        <iconify-icon icon="lucide:send" class="text-xl"></iconify-icon><span>Candidatures</span>
      </a>
      <a href="messages.html" class="${sideLinkClass(active, 'messages')}">
        <iconify-icon icon="lucide:message-square" class="text-xl"></iconify-icon><span>Messages</span>
        <span class="ml-auto bg-blue-600 text-white text-[10px] px-1.5 py-0.5 rounded-full">3</span>
      </a>
      <a href="profil-talent.html" class="${sideLinkClass(active, 'profil')}">
        <iconify-icon icon="lucide:user" class="text-xl"></iconify-icon><span>Mon Profil</span>
      </a>
      <div class="pt-4 pb-2 px-4 text-[10px] font-bold text-slate-400 uppercase tracking-widest">Certification</div>
      <a href="verification-certificat.html" class="${sideLinkClass(active, 'verification')}">
        <iconify-icon icon="lucide:qr-code" class="text-xl"></iconify-icon><span>Vérifier mes Diplômes</span>
      </a>
      <a href="parametres.html" class="${sideLinkClass(active, 'parametres')}">
        <iconify-icon icon="lucide:settings" class="text-xl"></iconify-icon><span>Paramètres</span>
      </a>
    </nav>
    <div class="p-4 border-t border-slate-100">
      <a href="connexion.html" class="flex items-center gap-3 px-4 py-3 text-slate-600 hover:bg-red-50 hover:text-red-600 rounded-xl transition-all">
        <iconify-icon icon="lucide:log-out" class="text-xl"></iconify-icon><span>Déconnexion</span>
      </a>
    </div>`;

  const employerSidebar = (active = '') => `
    <a href="dashboard-entreprise.html" class="p-6 flex items-center gap-3">
      <div class="bg-blue-600 p-2 rounded-xl">
        <iconify-icon icon="lucide:shield-check" class="text-white text-xl"></iconify-icon>
      </div>
      <span class="text-xl font-bold tracking-tight text-blue-950">MboaConnect</span>
    </a>
    <nav class="flex-1 px-4 space-y-1 mt-2">
      <a href="dashboard-entreprise.html" class="${sideLinkClass(active, 'dashboard')}">
        <iconify-icon icon="lucide:layout-dashboard" class="text-xl"></iconify-icon><span>Tableau de bord</span>
      </a>
      <a href="entreprise-talents.html" class="${sideLinkClass(active, 'talents')}">
        <iconify-icon icon="lucide:users" class="text-xl"></iconify-icon><span>Trouver des Talents</span>
      </a>
      <a href="entreprise-offres.html" class="${sideLinkClass(active, 'offres')}">
        <iconify-icon icon="lucide:briefcase" class="text-xl"></iconify-icon><span>Offres d'emploi</span>
      </a>
      <a href="entreprise-candidatures.html" class="${sideLinkClass(active, 'candidatures')}">
        <iconify-icon icon="lucide:check-circle" class="text-xl"></iconify-icon><span>Candidatures</span>
        <span class="ml-auto badge badge-sm bg-blue-100 text-blue-600 font-bold border-none">+12</span>
      </a>
      <a href="verification-certificat.html" class="${sideLinkClass(active, 'verification')}">
        <iconify-icon icon="lucide:qr-code" class="text-xl"></iconify-icon><span>Vérifier Diplôme</span>
      </a>
      <a href="entreprise-statistiques.html" class="${sideLinkClass(active, 'statistiques')}">
        <iconify-icon icon="lucide:trending-up" class="text-xl"></iconify-icon><span>Statistiques</span>
      </a>
      <a href="entreprise-matching.html" class="${sideLinkClass(active, 'matching')}">
        <iconify-icon icon="lucide:sparkles" class="text-xl"></iconify-icon><span>Matching Pro</span>
      </a>
      <a href="entreprise-equipe.html" class="${sideLinkClass(active, 'equipe')}">
        <iconify-icon icon="lucide:message-square" class="text-xl"></iconify-icon><span>Équipe</span>
      </a>
      <a href="parametres.html" class="${sideLinkClass(active, 'parametres')}">
        <iconify-icon icon="lucide:settings" class="text-xl"></iconify-icon><span>Paramètres</span>
      </a>
    </nav>
    <div class="p-6 border-t border-slate-100">
      <a href="connexion.html" class="flex items-center gap-3 px-4 py-3 text-slate-400 hover:text-red-600 transition-all rounded-xl">
        <iconify-icon icon="lucide:log-out" class="text-xl"></iconify-icon><span>Déconnexion</span>
      </a>
    </div>`;

  const mount = () => {
    const header = document.getElementById('site-header');
    if (header) header.innerHTML = publicNav(header.dataset.active || '');

    const footer = document.getElementById('site-footer');
    if (footer) footer.innerHTML = publicFooter();

    const talent = document.getElementById('talent-sidebar');
    if (talent) talent.innerHTML = talentSidebar(talent.dataset.active || '');

    const employer = document.getElementById('employer-sidebar');
    if (employer) employer.innerHTML = employerSidebar(employer.dataset.active || '');

    const button = document.getElementById('mobile-menu-btn');
    const menu = document.getElementById('mobile-menu');
    if (button && menu) {
      button.addEventListener('click', () => {
        menu.classList.toggle('hidden');
        button.innerHTML = menu.classList.contains('hidden')
          ? '<iconify-icon icon="lucide:menu" class="text-2xl"></iconify-icon>'
          : '<iconify-icon icon="lucide:x" class="text-2xl"></iconify-icon>';
      });
    }
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', mount);
  } else {
    mount();
  }

  return { publicNav, publicFooter, talentSidebar, employerSidebar };
})();
