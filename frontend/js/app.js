/**
 * 3D Print Calc Pro - Main Application Controller
 */

const state = {
    user: null,
    printers: [],
    filaments: [],
    projects: [],
    currentProject: null,
    currentPlates: [],
    currentBOM: [],
    currentFailures: [],
    activeView: 'dashboard',
    dashboardStats: null,
    charts: {
        statusFunnel: null,
        financialTimeline: null,
        costBreakdown: null,
        topProjects: null,
    },
    reportFilter: {
        preset: 'this_month',
        startDate: '',
        endDate: '',
        dateField: 'created_at',
        activeTab: 'projects',
    },
    reportData: null,
    reportCharts: {
        printers: null,
        materials: null,
        failures: null,
        clients: null,
    },
};

// ================= UTILITIES & HELPERS =================

// Auto-select text on focus (Tab navigation or click) for all inputs and textareas
document.addEventListener('focus', (e) => {
    const el = e.target;
    if (el.tagName === 'INPUT' && el.type !== 'checkbox' && el.type !== 'radio' && el.type !== 'color') {
        requestAnimationFrame(() => el.select());
    } else if (el.tagName === 'TEXTAREA') {
        requestAnimationFrame(() => el.select());
    }
}, true);

// Syncs the native `title` tooltip of a <select> with its currently selected option text.
function syncSelectTitle(sel) {
    const opt = sel.options[sel.selectedIndex];
    sel.title = opt ? opt.text.trim() : '';
}

/**
 * Cleans slicer profile names by removing embedded project/file references,
 * e.g. "3D Prime PLA Basic(patolino-kratos.3mf)" -> "3D Prime PLA Basic"
 */
function cleanFilamentProfileName(profile, fileName = '') {
    if (!profile || typeof profile !== 'string') return '';
    let cleaned = profile.trim().replace(/^["']|["']$/g, '');
    cleaned = cleaned.replace(/\s*[\(\[][^()\[\]]*\.[a-z0-9_-]{2,6}\s*[\)\]]/gi, '');
    if (fileName && typeof fileName === 'string') {
        const base = fileName.replace(/^.*[\\\/]/, '').replace(/\.(?:gcode\.3mf|3mf|gcode|stl|step|stp|obj)$/i, '').trim();
        if (base && base.length >= 2) {
            const escaped = base.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
            cleaned = cleaned.replace(new RegExp(`\\s*[\\(\\[]\\s*${escaped}(?:\\.[^()\\[\\]]+)?\\s*[\\)\\]]`, 'gi'), '');
        }
    }
    cleaned = cleaned.replace(/\s{2,}/g, ' ').trim();
    return cleaned;
}

// Map filament color name or hex code to a native colored circle emoji
function getFilamentColorDot(colorHex, colorName = '') {
    const hex = (colorHex || '').toLowerCase();
    const name = (colorName || '').toLowerCase();

    if (name.includes('preto') || name.includes('black') || hex === '#000000' || hex === '#0f172a' || hex === '#1e293b') return '⬛';
    if (name.includes('branco') || name.includes('white') || hex === '#ffffff' || hex === '#f8fafc') return '⚪';
    if (name.includes('vermelho') || name.includes('red') || hex.startsWith('#ef') || hex.startsWith('#f871') || hex.startsWith('#dc')) return '🔴';
    if (name.includes('verde') || name.includes('green') || hex.startsWith('#10') || hex.startsWith('#22') || hex.startsWith('#05')) return '🟢';
    if (name.includes('azul') || name.includes('blue') || hex.startsWith('#3b') || hex.startsWith('#25') || hex.startsWith('#02') || hex.startsWith('#028')) return '🔵';
    if (name.includes('amarelo') || name.includes('dourado') || name.includes('yellow') || name.includes('gold') || hex.startsWith('#ea') || hex.startsWith('#f5') || hex.startsWith('#eab')) return '🟡';
    if (name.includes('roxo') || name.includes('purple') || name.includes('violet') || hex.startsWith('#a8') || hex.startsWith('#8b') || hex.startsWith('#7c')) return '🟣';
    if (name.includes('rosa') || name.includes('pink') || hex.startsWith('#ec') || hex.startsWith('#f4') || hex.startsWith('#db')) return '🩷';
    if (name.includes('laranja') || name.includes('orange') || hex.startsWith('#f9') || hex.startsWith('#ea5')) return '🟧';
    if (name.includes('marrom') || name.includes('brown') || name.includes('bege') || hex.startsWith('#78') || hex.startsWith('#92')) return '🟤';

    return '🟢'; // default fallback
}

// Find best matching inventory filament for a plate based on profile, material, color, and name
function findBestMatchingFilament(filaments, plateName = '', slicerProfile = '', filamentType = '', hexColor = '') {
    if (!filaments || filaments.length === 0) return null;

    const norm = (s) => (s ? String(s).toLowerCase().replace(/[^a-z0-9]/g, '') : '');
    const profNorm = norm(slicerProfile);
    const nameNorm = norm(plateName);
    const typeNorm = norm(filamentType);
    const hexNorm = norm(hexColor);

    const colorMatches = (fColor) => {
        if (!fColor) return false;
        const cNorm = norm(fColor);
        if (cNorm && (cNorm.includes(nameNorm) || nameNorm.includes(cNorm))) return true;
        const parts = String(fColor).toLowerCase().split(/[\s\-_]+/).map(p => norm(p)).filter(p => p.length >= 3);
        return parts.some(p => nameNorm.includes(p));
    };

    // 1. Highest priority: Brand match + Material match + Color match (from plate name or hex)
    for (const f of filaments) {
        const fBrand = norm(f.brand);
        const fMat = norm(f.material);
        if (fBrand && fMat && (profNorm.includes(fBrand) || fBrand.includes(profNorm)) && (profNorm.includes(fMat) || typeNorm.includes(fMat))) {
            if (colorMatches(f.color) || (hexNorm && norm(f.color_hex) === hexNorm)) {
                return f;
            }
        }
    }

    // 2. Material + Color match (e.g. if brand in slicer doesn't match catalog brand, but material & color match)
    for (const f of filaments) {
        const fMat = norm(f.material);
        if (fMat && (profNorm.includes(fMat) || typeNorm.includes(fMat))) {
            if (colorMatches(f.color) || (hexNorm && norm(f.color_hex) === hexNorm)) {
                return f;
            }
        }
    }

    // 3. Brand + Material match
    for (const f of filaments) {
        const fBrand = norm(f.brand);
        const fMat = norm(f.material);
        if (fBrand && fMat && (profNorm.includes(fBrand) || fBrand.includes(profNorm)) && (profNorm.includes(fMat) || typeNorm.includes(fMat))) {
            return f;
        }
    }

    // 4. Full profile name matches filament name or vice versa
    for (const f of filaments) {
        const fName = norm(f.name);
        if (fName && (profNorm.includes(fName) || fName.includes(profNorm))) {
            return f;
        }
    }

    // 5. Material match
    if (typeNorm) {
        const types = filamentType.split(',').map(s => norm(s)).filter(Boolean);
        for (const f of filaments) {
            const fMat = norm(f.material);
            if (fMat && types.includes(fMat)) {
                return f;
            }
        }
    }

    // Fallback: first filament
    return filaments[0];
}


// Wrap all <select> elements with .select-wrap so the CSS fade gradient works.
// Skips selects already inside .select-wrap or .relative (filament dot wrapper).
function wrapSelectsWithFade(root = document) {
    root.querySelectorAll('select').forEach(sel => {
        const parent = sel.parentElement;
        // Always keep the title in sync (covers re-runs after dynamic renders)
        syncSelectTitle(sel);
        if (!parent || parent.classList.contains('select-wrap')) return;
        // The filament selector already sits inside a `relative` div — add the class there
        if (parent.classList.contains('relative')) {
            parent.classList.add('select-wrap');
            return;
        }
        // Wrap bare selects
        const wrapper = document.createElement('div');
        wrapper.className = 'select-wrap';
        parent.insertBefore(wrapper, sel);
        wrapper.appendChild(sel);
    });
}

// Run once on DOM ready, then watch for dynamically added selects
document.addEventListener('DOMContentLoaded', () => wrapSelectsWithFade());

// Keep title in sync whenever the user picks a new option
document.addEventListener('change', (e) => {
    if (e.target.tagName === 'SELECT') syncSelectTitle(e.target);
}, true);

// MutationObserver: re-wrap whenever new nodes are injected (e.g. plate cards)
if (typeof MutationObserver !== 'undefined' && typeof document !== 'undefined' && document.body) {
    new MutationObserver((mutations) => {
        for (const m of mutations) {
            if (m.addedNodes.length) wrapSelectsWithFade(document);
        }
    }).observe(document.body, { childList: true, subtree: true });
}


function formatCurrency(val) {
    const num = Number(val) || 0;
    return num.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
}

function parseLocaleFloat(val, fallback = 0) {
    if (val === null || val === undefined || val === '') return fallback;
    if (typeof val === 'number') return isNaN(val) ? fallback : val;

    let str = String(val).trim();
    // Strip non-numeric prefixes like R$, $, etc.
    str = str.replace(/^[^\d\-+]+/, '');
    if (!str) return fallback;

    const lastDot = str.lastIndexOf('.');
    const lastComma = str.lastIndexOf(',');
    if (lastDot !== -1 && lastComma !== -1) {
        if (lastComma > lastDot) {
            // Brazilian format: 1.234,56 -> remove dots, replace comma with dot
            str = str.replace(/\./g, '').replace(',', '.');
        } else {
            // US format: 1,234.56 -> remove commas
            str = str.replace(/,/g, '');
        }
    } else if (lastComma !== -1) {
        // Comma only (e.g. 56,50)
        str = str.replace(',', '.');
    }

    const num = parseFloat(str);
    return isNaN(num) ? fallback : num;
}

function normalizeSearchText(str) {
    return (str || '')
        .toString()
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .toLowerCase()
        .trim();
}

function matchesSearch(text, term) {
    const normTerm = normalizeSearchText(term);
    if (!normTerm) return true;
    const normText = normalizeSearchText(text);
    if (normText.includes(normTerm)) return true;
    const words = normTerm.split(/\s+/).filter(Boolean);
    return words.every(word => normText.includes(word));
}

// Issue #27: Dynamic phone masking for commercial phones and WhatsApp
function formatPhoneInput(value) {
    if (!value) return '';
    const digits = String(value).replace(/\D/g, '').slice(0, 11);
    if (digits.length <= 2) {
        return digits.length > 0 ? `(${digits}` : '';
    }
    if (digits.length <= 6) {
        return `(${digits.slice(0, 2)}) ${digits.slice(2)}`;
    }
    if (digits.length <= 10) {
        return `(${digits.slice(0, 2)}) ${digits.slice(2, 6)}-${digits.slice(6)}`;
    }
    return `(${digits.slice(0, 2)}) ${digits.slice(2, 7)}-${digits.slice(7, 11)}`;
}
window.formatPhoneInput = formatPhoneInput;

function attachPhoneMask(inputEl) {
    if (!inputEl) return;
    inputEl.addEventListener('input', (e) => {
        const val = e.target.value;
        const formatted = formatPhoneInput(val);
        if (formatted !== val) {
            e.target.value = formatted;
        }
    });
}
window.attachPhoneMask = attachPhoneMask;

// Global enhancement for numeric inputs: allows seamless decimal input with comma or dot across all browser locales
// Avoids HTML5 value sanitization wiping out trailing-dot values (e.g. '56.')
document.addEventListener('focusin', (e) => {
    const target = e.target;
    if (target && target.tagName === 'INPUT' && target.type === 'number') {
        target.dataset.originalType = 'number';
        target.type = 'text';
        target.inputMode = 'decimal';
    }
});

document.addEventListener('focusout', (e) => {
    const target = e.target;
    if (target && target.tagName === 'INPUT' && target.dataset.originalType === 'number') {
        if (target.value && target.value.trim() !== '') {
            const parsed = parseLocaleFloat(target.value, null);
            if (parsed !== null && !isNaN(parsed)) {
                target.value = parsed;
            }
        }
        target.type = 'number';
        delete target.dataset.originalType;
        target.dispatchEvent(new Event('change', { bubbles: true }));
    }
});

document.addEventListener('beforeinput', (e) => {
    const target = e.target;
    if (target && target.tagName === 'INPUT' && (target.type === 'number' || target.dataset.originalType === 'number')) {
        if (e.data === ',') {
            if (target.type === 'number') {
                target.dataset.originalType = 'number';
                target.type = 'text';
                target.inputMode = 'decimal';
            }
            if ((target.value.includes(',') || target.value.includes('.')) && !window.getSelection()?.toString()) {
                e.preventDefault();
            }
        }
    }
});

document.addEventListener('keydown', (e) => {
    const target = e.target;
    if (target && target.tagName === 'INPUT' && (target.type === 'number' || target.dataset.originalType === 'number')) {
        if (e.key === ',' || e.key === 'Decimal') {
            if (target.type === 'number') {
                target.dataset.originalType = 'number';
                target.type = 'text';
                target.inputMode = 'decimal';
            }
            if ((target.value.includes(',') || target.value.includes('.')) && !window.getSelection()?.toString()) {
                e.preventDefault();
            }
        }
    }
});

document.addEventListener('paste', (e) => {
    const target = e.target;
    if (target && target.tagName === 'INPUT' && (target.type === 'number' || target.dataset.originalType === 'number')) {
        const text = (e.clipboardData || window.clipboardData)?.getData('text');
        if (text && (text.includes(',') || text.includes('R$') || text.includes('.'))) {
            const val = parseLocaleFloat(text, null);
            if (val !== null && !isNaN(val)) {
                e.preventDefault();
                target.value = val;
                target.dispatchEvent(new Event('input', { bubbles: true }));
                target.dispatchEvent(new Event('change', { bubbles: true }));
            }
        }
    }
});

function normalizeNumericInputs() {
    document.querySelectorAll('input[data-original-type="number"]').forEach(inp => {
        if (inp.value && inp.value.trim() !== '') {
            const parsed = parseLocaleFloat(inp.value, null);
            if (parsed !== null && !isNaN(parsed)) inp.value = parsed;
        }
        inp.type = 'number';
        delete inp.dataset.originalType;
    });
}

function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    if (!container) return;

    const colors = {
        success: 'bg-emerald-600 text-white border-emerald-500',
        error: 'bg-red-600 text-white border-red-500',
        info: 'bg-blue-600 text-white border-blue-500',
    };

    const toast = document.createElement('div');
    toast.className = `p-3 rounded-lg border shadow-lg text-xs font-semibold flex items-center gap-2 pointer-events-auto transition-all transform duration-300 translate-y-2 opacity-0 ${colors[type] || colors.info}`;
    toast.innerHTML = `<span>${message}</span>`;
    container.appendChild(toast);

    setTimeout(() => {
        toast.classList.remove('translate-y-2', 'opacity-0');
    }, 10);

    setTimeout(() => {
        toast.classList.add('opacity-0', 'translate-y-2');
        setTimeout(() => toast.remove(), 300);
    }, 3500);
}

function refreshIcons() {
    if (window.lucide) {
        window.lucide.createIcons();
    }
}

// ================= ROUTING & NAVIGATION =================

function getRouteFromHash() {
    if (typeof window === 'undefined' || !window.location || typeof window.location.hash !== 'string') {
        return { view: 'dashboard', params: {} };
    }
    const hashStr = window.location.hash.replace(/^#\/?/, '').trim();
    if (!hashStr) {
        return { view: 'dashboard', params: {} };
    }
    const [viewPart, queryPart] = hashStr.split('?');
    const view = viewPart.toLowerCase();
    const validViews = ['dashboard', 'projects', 'project-editor', 'printers', 'filaments', 'settings', 'reports'];
    const params = {};
    if (queryPart) {
        const searchParams = new URLSearchParams(queryPart);
        for (const [k, v] of searchParams.entries()) {
            params[k] = v;
        }
    }
    return {
        view: validViews.includes(view) ? view : 'dashboard',
        params
    };
}

async function applyRoute(route) {
    if (route.view === 'project-editor') {
        if (route.params.id) {
            const projId = parseInt(route.params.id, 10);
            if (!isNaN(projId)) {
                if (!state.currentProject || state.currentProject.id !== projId) {
                    await editProject(projId);
                    return;
                }
            }
        } else if (!state.currentProject && (!state.currentPlates || state.currentPlates.length === 0)) {
            openNewProject();
            return;
        }
    }
    navigateTo(route.view);
}

function navigateTo(viewName) {
    state.activeView = viewName;

    const views = ['dashboard', 'projects', 'project-editor', 'printers', 'filaments', 'settings', 'reports'];
    views.forEach(v => {
        const el = document.getElementById(`view-${v}`);
        if (el) el.classList.add('hidden');

        const navBtn = document.getElementById(`nav-${v}`);
        if (navBtn) {
            navBtn.classList.remove('bg-blue-600', 'text-white');
            navBtn.classList.add('text-slate-300');
        }
    });

    const activeEl = document.getElementById(`view-${viewName}`);
    if (activeEl) activeEl.classList.remove('hidden');

    const activeNav = document.getElementById(`nav-${viewName}`);
    if (activeNav) {
        activeNav.classList.remove('text-slate-300');
        activeNav.classList.add('bg-blue-600', 'text-white');
    }

    const titles = {
        'dashboard': 'Visão Geral',
        'projects': 'Projetos & Orçamentos',
        'project-editor': 'Editar Orçamento',
        'printers': 'Minhas Impressoras',
        'filaments': 'Meus Filamentos',
        'settings': 'Configurações & Taxas',
        'reports': 'Relatórios & BI',
    };
    const titleEl = document.getElementById('view-title');
    if (titleEl) titleEl.textContent = titles[viewName] || 'Painel';

    const defaultTopTitle = document.getElementById('topbar-default-title');
    const editorTopTitle = document.getElementById('topbar-editor-title');
    if (defaultTopTitle && editorTopTitle) {
        if (viewName === 'project-editor') {
            defaultTopTitle.classList.add('hidden');
            editorTopTitle.classList.remove('hidden');
            editorTopTitle.classList.add('flex');
            if (typeof refreshIcons === 'function') refreshIcons();
        } else {
            defaultTopTitle.classList.remove('hidden');
            editorTopTitle.classList.add('hidden');
            editorTopTitle.classList.remove('flex');
        }
    }

    // Reload views if needed
    if (viewName === 'dashboard') {
        loadDashboard();
    } else {
        destroyDashboardCharts();
    }
    if (viewName === 'reports') {
        loadReportsView();
    } else {
        destroyReportCharts();
    }
    if (viewName === 'projects') renderProjectsTable();
    if (viewName === 'printers') {
        const inp = document.getElementById('printer-search-input');
        if (inp) inp.value = '';
        const st = document.getElementById('printer-status-filter');
        if (st) st.value = 'all';
        renderPrintersGrid();
    }
    if (viewName === 'filaments') {
        const inp = document.getElementById('filament-search-input');
        if (inp) inp.value = '';
        const mat = document.getElementById('filament-material-filter');
        if (mat) mat.value = '';
        renderFilamentsGrid();
    }
    if (viewName === 'settings') populateSettingsForm();
    if (viewName === 'project-editor') {
        if (typeof requestAnimationFrame !== 'undefined') {
            requestAnimationFrame(() => updateSummaryPanelHeight());
        } else {
            updateSummaryPanelHeight();
        }
    }

    if (typeof initSmoothScroll === 'function') {
        initSmoothScroll();
    }
    const mainEl = typeof document.querySelector === 'function' ? document.querySelector('main') : null;
    if (mainEl && typeof mainEl.scrollTo === 'function') {
        mainEl.scrollTo({ top: 0, behavior: 'smooth' });
    }

    // Sync URL hash
    if (typeof window !== 'undefined' && window.location && typeof window.location.hash === 'string') {
        let targetHash = `#/${viewName}`;
        if (viewName === 'project-editor' && state.currentProject && state.currentProject.id) {
            targetHash = `#/${viewName}?id=${state.currentProject.id}`;
        }
        const currentRoute = getRouteFromHash();
        const currentId = currentRoute.params.id ? parseInt(currentRoute.params.id, 10) : null;
        const targetId = (viewName === 'project-editor' && state.currentProject?.id) ? state.currentProject.id : null;
        if (currentRoute.view !== viewName || currentId !== targetId) {
            window.location.hash = targetHash;
        }
    }

    refreshIcons();
}

if (typeof window !== 'undefined' && window.addEventListener) {
    window.addEventListener('hashchange', async () => {
        if (!state.user) return;
        const route = getRouteFromHash();
        const curId = route.params.id ? parseInt(route.params.id, 10) : null;
        const activeId = (state.activeView === 'project-editor' && state.currentProject?.id) ? state.currentProject.id : null;

        if (route.view !== state.activeView || (route.view === 'project-editor' && curId !== activeId)) {
            await applyRoute(route);
        }
    });
}

// ================= AUTH FLOWS =================

function switchAuthTab(tab) {
    const loginForm = document.getElementById('form-login');
    const regForm = document.getElementById('form-register');
    const loginBtn = document.getElementById('tab-login-btn');
    const regBtn = document.getElementById('tab-register-btn');

    if (tab === 'login') {
        loginForm.classList.remove('hidden');
        regForm.classList.add('hidden');
        loginBtn.classList.add('border-blue-500', 'text-blue-400');
        loginBtn.classList.remove('border-transparent', 'text-slate-400');
        regBtn.classList.remove('border-blue-500', 'text-blue-400');
        regBtn.classList.add('border-transparent', 'text-slate-400');
    } else {
        loginForm.classList.add('hidden');
        regForm.classList.remove('hidden');
        regBtn.classList.add('border-blue-500', 'text-blue-400');
        regBtn.classList.remove('border-transparent', 'text-slate-400');
        loginBtn.classList.remove('border-blue-500', 'text-blue-400');
        loginBtn.classList.add('border-transparent', 'text-slate-400');
    }
}

async function handleLogin(e) {
    e.preventDefault();
    const email = document.getElementById('login-email').value;
    const password = document.getElementById('login-password').value;

    try {
        const res = await API.auth.login(email, password);
        state.user = res.user;
        document.getElementById('auth-modal').classList.add('hidden');
        showToast('Login realizado com sucesso!', 'success');
        updateUserUI();
        await loadAllData();
        const route = getRouteFromHash();
        await applyRoute(route);
    } catch (err) {
        showToast(err.message, 'error');
    }
}

async function handleRegister(e) {
    e.preventDefault();
    const name = document.getElementById('reg-name').value;
    const company = document.getElementById('reg-company').value;
    const email = document.getElementById('reg-email').value;
    const password = document.getElementById('reg-password').value;

    try {
        const res = await API.auth.register(email, password, name, company);
        state.user = res.user;
        document.getElementById('auth-modal').classList.add('hidden');
        showToast('Conta criada com sucesso! Sua conta inicia 100% limpa.', 'success');
        updateUserUI();
        await loadAllData();
        navigateTo('dashboard');
    } catch (err) {
        showToast(err.message, 'error');
    }
}

function updateUserUI() {
    if (!state.user) return;
    const nameEl = document.getElementById('user-display-name');
    const compEl = document.getElementById('user-display-company');
    const avatarEl = document.getElementById('user-avatar');

    const displayName = state.user.full_name || state.user.email.split('@')[0];
    if (nameEl) nameEl.textContent = displayName;
    if (compEl) compEl.textContent = state.user.company_name || 'Profissional Autônomo';
    if (avatarEl) avatarEl.textContent = displayName.charAt(0).toUpperCase();
}

// ================= DATA LOADING =================

async function loadAllData() {
    try {
        const [printers, filaments, projects] = await Promise.all([
            API.printers.list(),
            API.filaments.list(),
            API.projects.list(),
        ]);
        state.printers = printers || [];
        state.filaments = filaments || [];
        state.projects = projects || [];
    } catch (err) {
        console.error("Erro carregando dados:", err);
    }
}

// ================= DASHBOARD & PERIOD FILTER =================

function calculatePresetDates(preset) {
    const now = new Date();
    const pad = (n) => String(n).padStart(2, '0');
    const toYMD = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

    if (preset === 'today') {
        const str = toYMD(now);
        return { startDate: str, endDate: str };
    }
    if (preset === 'last_7d') {
        const d = new Date(now);
        d.setDate(d.getDate() - 6);
        return { startDate: toYMD(d), endDate: toYMD(now) };
    }
    if (preset === 'last_30d') {
        const d = new Date(now);
        d.setDate(d.getDate() - 29);
        return { startDate: toYMD(d), endDate: toYMD(now) };
    }
    if (preset === 'this_month') {
        const start = new Date(now.getFullYear(), now.getMonth(), 1);
        const end = new Date(now.getFullYear(), now.getMonth() + 1, 0);
        return { startDate: toYMD(start), endDate: toYMD(end) };
    }
    if (preset === 'last_month') {
        const start = new Date(now.getFullYear(), now.getMonth() - 1, 1);
        const end = new Date(now.getFullYear(), now.getMonth(), 0);
        return { startDate: toYMD(start), endDate: toYMD(end) };
    }
    if (preset === 'this_year') {
        const start = new Date(now.getFullYear(), 0, 1);
        const end = new Date(now.getFullYear(), 11, 31);
        return { startDate: toYMD(start), endDate: toYMD(end) };
    }
    return { startDate: '', endDate: '' };
}

function formatDateBr(ymd) {
    if (!ymd || ymd.length < 10) return ymd || '';
    const parts = ymd.slice(0, 10).split('-');
    if (parts.length === 3) return `${parts[2]}/${parts[1]}/${parts[0]}`;
    return ymd;
}

function updateDashboardPeriodUI() {
    const chips = document.querySelectorAll('#dashboard-period-presets .period-chip');
    chips.forEach(chip => {
        if (chip.dataset.preset === state.reportFilter.preset) {
            chip.classList.add('period-chip-active', 'bg-blue-600', 'text-white');
            chip.classList.remove('bg-slate-800', 'text-slate-300');
        } else {
            chip.classList.remove('period-chip-active', 'bg-blue-600', 'text-white');
            chip.classList.add('bg-slate-800', 'text-slate-300');
        }
    });
    const startInp = document.getElementById('dashboard-start-date');
    const endInp = document.getElementById('dashboard-end-date');
    if (startInp) startInp.value = state.reportFilter.startDate || '';
    if (endInp) endInp.value = state.reportFilter.endDate || '';

    const label = document.getElementById('dashboard-period-label');
    if (label) {
        if (state.reportFilter.startDate && state.reportFilter.endDate) {
            label.textContent = `${formatDateBr(state.reportFilter.startDate)} até ${formatDateBr(state.reportFilter.endDate)}`;
        } else {
            label.textContent = 'Todo o histórico de orçamentos e custos';
        }
    }
}

function setDashboardPeriod(preset) {
    state.reportFilter.preset = preset;
    const { startDate, endDate } = calculatePresetDates(preset);
    state.reportFilter.startDate = startDate;
    state.reportFilter.endDate = endDate;
    loadDashboard();
}

function applyDashboardCustomDates() {
    const startInp = document.getElementById('dashboard-start-date');
    const endInp = document.getElementById('dashboard-end-date');
    state.reportFilter.preset = 'custom';
    state.reportFilter.startDate = startInp ? startInp.value : '';
    state.reportFilter.endDate = endInp ? endInp.value : '';
    loadDashboard();
}

async function loadDashboard() {
    await loadAllData();
    if (!state.reportFilter.startDate && state.reportFilter.preset === 'this_month') {
        const { startDate, endDate } = calculatePresetDates('this_month');
        state.reportFilter.startDate = startDate;
        state.reportFilter.endDate = endDate;
    }
    try {
        const params = {};
        if (state.reportFilter.startDate) params.start_date = state.reportFilter.startDate;
        if (state.reportFilter.endDate) params.end_date = state.reportFilter.endDate;
        if (state.reportFilter.dateField) params.date_field = state.reportFilter.dateField;
        state.dashboardStats = await API.projects.getDashboardStats(params);
    } catch (e) {
        console.warn("Erro ao buscar dashboard stats:", e);
        state.dashboardStats = null;
    }
    renderDashboard();
    updateDashboardPeriodUI();
}

function destroyDashboardCharts() {
    if (state.charts) {
        for (const key of Object.keys(state.charts)) {
            if (state.charts[key]) {
                try {
                    state.charts[key].destroy();
                } catch (e) {
                    console.warn("Erro destruindo gráfico:", e);
                }
                state.charts[key] = null;
            }
        }
    }
}

function renderDashboard() {
    const stats = state.dashboardStats;

    // 1. Update Operational Stat Counters
    const statProjects = document.getElementById('stat-projects-count');
    const statPrinters = document.getElementById('stat-printers-count');
    const statFilaments = document.getElementById('stat-filaments-count');
    const statActive = document.getElementById('stat-active-quotes');

    const totalProjects = stats ? stats.total_projects : (state.projects ? state.projects.length : 0);
    const totalPrinters = stats ? stats.total_printers : (state.printers ? state.printers.length : 0);
    const totalFilaments = stats ? stats.total_filaments : (state.filaments ? state.filaments.length : 0);
    const activeQuotes = stats ? stats.active_quotes : (state.projects 
        ? state.projects.filter(p => ['draft', 'quoted', 'in_production'].includes(p.status)).length 
        : 0);

    if (statProjects) statProjects.textContent = totalProjects;
    if (statPrinters) statPrinters.textContent = totalPrinters;
    if (statFilaments) statFilaments.textContent = totalFilaments;
    if (statActive) statActive.textContent = activeQuotes;

    // 2. Update Financial KPI Highlights
    const revApprovedEl = document.getElementById('stat-revenue-approved');
    const revPipelineEl = document.getElementById('stat-revenue-pipeline');
    const netProfitEl = document.getElementById('stat-net-profit');
    const marginLabelEl = document.getElementById('stat-profit-margin-label');
    const printHoursEl = document.getElementById('stat-total-print-hours');
    const filamentLabelEl = document.getElementById('stat-filament-kg-label');

    if (revApprovedEl) revApprovedEl.textContent = formatCurrency(stats ? stats.total_revenue_approved : 0);
    if (revPipelineEl) revPipelineEl.textContent = formatCurrency(stats ? stats.pipeline_revenue : 0);
    if (netProfitEl) netProfitEl.textContent = formatCurrency(stats ? stats.total_net_profit : 0);
    if (marginLabelEl) {
        const margin = stats ? stats.avg_profit_margin_percent : 0;
        marginLabelEl.innerHTML = `<i data-lucide="percent" class="w-3 h-3 text-teal-400"></i> Margem média: ${margin.toFixed(1)}%`;
    }
    if (printHoursEl) {
        const hrs = stats ? stats.total_print_hours : 0;
        printHoursEl.textContent = `${hrs.toFixed(1)} h`;
    }
    if (filamentLabelEl) {
        const kg = stats ? stats.total_filament_kg : 0;
        filamentLabelEl.innerHTML = `<i data-lucide="cylinder" class="w-3 h-3 text-amber-400"></i> Filamento: ${kg.toFixed(2)} kg`;
    }

    // 3. Toggle Empty Account Onboarding Banner
    const emptyBanner = document.getElementById('dashboard-empty-banner');
    if (emptyBanner) {
        const isEmptyAccount = totalProjects === 0 && totalPrinters === 0 && totalFilaments === 0;
        if (isEmptyAccount) {
            emptyBanner.classList.remove('hidden');
        } else {
            emptyBanner.classList.add('hidden');
        }
    }

    // 4. Render Visual Analytics Charts
    renderDashboardCharts(stats);

    // 5. Render Recent Projects Table
    renderRecentProjects();

    refreshIcons();
}

function renderDashboardCharts(stats) {
    if (!window.Chart) {
        console.warn("Chart.js ainda não carregado.");
        return;
    }

    // Set standard Chart.js Dark Mode Themes
    Chart.defaults.color = '#94a3b8';
    Chart.defaults.font.family = "'Inter', system-ui, -apple-system, sans-serif";
    Chart.defaults.font.size = 11;
    if (Chart.defaults.plugins?.tooltip) {
        Chart.defaults.plugins.tooltip.backgroundColor = '#0f172a';
        Chart.defaults.plugins.tooltip.titleColor = '#ffffff';
        Chart.defaults.plugins.tooltip.bodyColor = '#cbd5e1';
        Chart.defaults.plugins.tooltip.borderColor = '#334155';
        Chart.defaults.plugins.tooltip.borderWidth = 1;
        Chart.defaults.plugins.tooltip.padding = 10;
        Chart.defaults.plugins.tooltip.cornerRadius = 8;
    }

    destroyDashboardCharts();

    const hasProjects = stats && stats.total_projects > 0;

    // --- Chart 1: Pipeline de Orçamentos (Status) ---
    const funnelCanvas = document.getElementById('chart-status-funnel');
    const funnelEmpty = document.getElementById('chart-status-funnel-empty');
    const funnelBadge = document.getElementById('chart-status-total-badge');

    if (funnelBadge) {
        funnelBadge.textContent = `${stats ? stats.total_projects : 0} orçamentos`;
    }

    if (funnelCanvas && funnelEmpty) {
        if (!hasProjects) {
            funnelCanvas.classList.add('hidden');
            funnelEmpty.classList.remove('hidden');
        } else {
            funnelCanvas.classList.remove('hidden');
            funnelEmpty.classList.add('hidden');

            const statusKeys = ['draft', 'quoted', 'approved', 'in_production', 'completed', 'cancelled'];
            const statusLabels = ['Rascunho', 'Orçado', 'Aprovado', 'Em Produção', 'Concluído', 'Cancelado'];
            const statusColors = ['#64748b', '#3b82f6', '#10b981', '#8b5cf6', '#06b6d4', '#ef4444'];
            const counts = statusKeys.map(k => (stats.status_counts && stats.status_counts[k]) || 0);

            state.charts.statusFunnel = new Chart(funnelCanvas, {
                type: 'doughnut',
                data: {
                    labels: statusLabels,
                    datasets: [{
                        data: counts,
                        backgroundColor: statusColors,
                        borderColor: '#151d2e',
                        borderWidth: 3,
                        hoverOffset: 6,
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    cutout: '68%',
                    plugins: {
                        legend: {
                            position: 'bottom',
                            labels: {
                                usePointStyle: true,
                                pointStyle: 'circle',
                                boxWidth: 8,
                                padding: 12,
                                font: { size: 11, weight: '500' }
                            }
                        },
                        tooltip: {
                            callbacks: {
                                label: (ctx) => {
                                    const key = statusKeys[ctx.dataIndex];
                                    const val = stats.status_values ? (stats.status_values[key] || 0) : 0;
                                    return ` ${ctx.label}: ${ctx.raw} un (${formatCurrency(val)})`;
                                }
                            }
                        }
                    }
                }
            });
        }
    }

    // --- Chart 2: Faturamento & Lucratividade Temporal ---
    const timelineCanvas = document.getElementById('chart-financial-timeline');
    const timelineEmpty = document.getElementById('chart-financial-timeline-empty');

    if (timelineCanvas && timelineEmpty) {
        const timeline = stats ? stats.monthly_timeline : [];
        const hasTimelineData = timeline.length > 0 && timeline.some(t => t.revenue > 0 || t.base_cost > 0);

        if (!hasTimelineData) {
            timelineCanvas.classList.add('hidden');
            timelineEmpty.classList.remove('hidden');
        } else {
            timelineCanvas.classList.remove('hidden');
            timelineEmpty.classList.add('hidden');

            state.charts.financialTimeline = new Chart(timelineCanvas, {
                type: 'bar',
                data: {
                    labels: timeline.map(t => t.month_label),
                    datasets: [
                        {
                            label: 'Faturamento',
                            data: timeline.map(t => t.revenue),
                            backgroundColor: 'rgba(59, 130, 246, 0.8)',
                            hoverBackgroundColor: '#3b82f6',
                            borderRadius: 6,
                            order: 2,
                        },
                        {
                            label: 'Custo Base',
                            data: timeline.map(t => t.base_cost),
                            backgroundColor: 'rgba(245, 158, 11, 0.75)',
                            hoverBackgroundColor: '#f59e0b',
                            borderRadius: 6,
                            order: 3,
                        },
                        {
                            label: 'Lucro Líquido',
                            type: 'line',
                            data: timeline.map(t => t.net_profit),
                            borderColor: '#10b981',
                            backgroundColor: 'rgba(16, 185, 129, 0.12)',
                            fill: true,
                            tension: 0.35,
                            pointRadius: 4,
                            pointHoverRadius: 6,
                            pointBackgroundColor: '#10b981',
                            order: 1,
                        }
                    ]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        x: {
                            grid: { display: false },
                            ticks: { color: '#94a3b8', font: { size: 10 } }
                        },
                        y: {
                            grid: { color: 'rgba(51, 65, 85, 0.35)' },
                            ticks: {
                                color: '#94a3b8',
                                font: { family: "'JetBrains Mono', monospace", size: 10 },
                                callback: (v) => formatCurrency(v)
                            }
                        }
                    },
                    plugins: {
                        legend: {
                            position: 'bottom',
                            labels: {
                                usePointStyle: true,
                                pointStyle: 'circle',
                                boxWidth: 8,
                                padding: 12,
                                font: { size: 11, weight: '500' }
                            }
                        },
                        tooltip: {
                            callbacks: {
                                label: (ctx) => ` ${ctx.dataset.label}: ${formatCurrency(ctx.raw)}`
                            }
                        }
                    }
                }
            });
        }
    }

    // --- Chart 3: Estrutura de Custos & Lucro da Oficina ---
    const costCanvas = document.getElementById('chart-cost-breakdown');
    const costEmpty = document.getElementById('chart-cost-breakdown-empty');

    if (costCanvas && costEmpty) {
        const cb = stats ? stats.cost_breakdown : null;
        const cbValues = cb ? [
            cb.material_cost || 0,
            cb.machine_energy_cost || 0,
            cb.labor_cost || 0,
            cb.bom_cost || 0,
            cb.net_profit || 0
        ] : [0, 0, 0, 0, 0];

        const hasCostData = cbValues.some(v => v > 0);

        if (!hasCostData) {
            costCanvas.classList.add('hidden');
            costEmpty.classList.remove('hidden');
        } else {
            costCanvas.classList.remove('hidden');
            costEmpty.classList.add('hidden');

            const cbLabels = ['Filamento', 'Máquina & Energia', 'Mão de Obra', 'Insumos BOM', 'Lucro Líquido'];
            const cbColors = ['#8b5cf6', '#3b82f6', '#f59e0b', '#64748b', '#10b981'];

            state.charts.costBreakdown = new Chart(costCanvas, {
                type: 'doughnut',
                data: {
                    labels: cbLabels,
                    datasets: [{
                        data: cbValues,
                        backgroundColor: cbColors,
                        borderColor: '#151d2e',
                        borderWidth: 3,
                        hoverOffset: 6,
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    cutout: '65%',
                    plugins: {
                        legend: {
                            position: 'bottom',
                            labels: {
                                usePointStyle: true,
                                pointStyle: 'circle',
                                boxWidth: 8,
                                padding: 12,
                                font: { size: 11, weight: '500' }
                            }
                        },
                        tooltip: {
                            callbacks: {
                                label: (ctx) => ` ${ctx.label}: ${formatCurrency(ctx.raw)}`
                            }
                        }
                    }
                }
            });
        }
    }

    // --- Chart 4: Top Projetos por Faturamento & Horas ---
    const topCanvas = document.getElementById('chart-top-projects');
    const topEmpty = document.getElementById('chart-top-projects-empty');

    if (topCanvas && topEmpty) {
        const topProjects = (stats && stats.top_projects) || [];

        if (topProjects.length === 0) {
            topCanvas.classList.add('hidden');
            topEmpty.classList.remove('hidden');
        } else {
            topCanvas.classList.remove('hidden');
            topEmpty.classList.add('hidden');

            const projLabels = topProjects.map(p => {
                const name = p.name || 'Sem título';
                return name.length > 18 ? name.substring(0, 16) + '...' : name;
            });

            state.charts.topProjects = new Chart(topCanvas, {
                type: 'bar',
                data: {
                    labels: projLabels,
                    datasets: [
                        {
                            label: 'Faturamento',
                            data: topProjects.map(p => p.final_price),
                            backgroundColor: 'rgba(59, 130, 246, 0.85)',
                            hoverBackgroundColor: '#3b82f6',
                            borderRadius: 4,
                        },
                        {
                            label: 'Lucro Líquido',
                            data: topProjects.map(p => p.net_profit),
                            backgroundColor: 'rgba(16, 185, 129, 0.85)',
                            hoverBackgroundColor: '#10b981',
                            borderRadius: 4,
                        }
                    ]
                },
                options: {
                    indexAxis: 'y',
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        x: {
                            grid: { color: 'rgba(51, 65, 85, 0.35)' },
                            ticks: {
                                color: '#94a3b8',
                                font: { family: "'JetBrains Mono', monospace", size: 10 },
                                callback: (v) => formatCurrency(v)
                            }
                        },
                        y: {
                            grid: { display: false },
                            ticks: { color: '#e2e8f0', font: { size: 11, weight: '500' } }
                        }
                    },
                    plugins: {
                        legend: {
                            position: 'bottom',
                            labels: {
                                usePointStyle: true,
                                pointStyle: 'circle',
                                boxWidth: 8,
                                padding: 12,
                                font: { size: 11, weight: '500' }
                            }
                        },
                        tooltip: {
                            callbacks: {
                                label: (ctx) => ` ${ctx.dataset.label}: ${formatCurrency(ctx.raw)}`,
                                afterLabel: (ctx) => {
                                    const p = topProjects[ctx.dataIndex];
                                    return p ? `Horas de impressão: ${p.print_hours.toFixed(1)} h` : '';
                                }
                            }
                        }
                    }
                }
            });
        }
    }
}

function renderRecentProjects() {
    const recentContainer = document.getElementById('dashboard-recent-projects');
    if (!recentContainer) return;

    const projects = state.projects || [];
    if (projects.length === 0) {
        recentContainer.innerHTML = `
            <div class="text-center py-10 px-4">
                <div class="w-12 h-12 rounded-2xl bg-blue-500/10 text-blue-400 border border-blue-500/20 flex items-center justify-center mx-auto mb-3 shadow-inner">
                    <i data-lucide="inbox" class="w-6 h-6"></i>
                </div>
                <h4 class="text-sm font-semibold text-white">Nenhum orçamento cadastrado ainda</h4>
                <p class="text-xs text-slate-400 mt-1 max-w-sm mx-auto">
                    Crie seu primeiro projeto para visualizar métricas em tempo real e gerar propostas comerciais em PDF.
                </p>
                <button onclick="openNewProject()" class="btn-primary mt-4 py-2 px-4 text-xs font-semibold rounded-lg shadow-md shadow-blue-600/20 inline-flex items-center gap-1.5 transition-all">
                    <i data-lucide="plus" class="w-3.5 h-3.5"></i> Criar seu primeiro orçamento
                </button>
            </div>
        `;
        refreshIcons();
        return;
    }

    const recent = projects.slice(0, 5);
    recentContainer.innerHTML = `
        <table class="w-full text-left text-xs">
            <thead>
                <tr class="border-b border-slate-800 bg-slate-900/60 text-slate-400 uppercase tracking-wider font-semibold text-[11px]">
                    <th class="py-3 px-3">Projeto</th>
                    <th class="py-3 px-3">Cliente</th>
                    <th class="py-3 px-3 text-center">Placas</th>
                    <th class="py-3 px-3">Tempo Est.</th>
                    <th class="py-3 px-3">Valor Final</th>
                    <th class="py-3 px-3 text-center whitespace-nowrap">Status</th>
                    <th class="py-3 px-3 text-right">Ações</th>
                </tr>
            </thead>
            <tbody class="divide-y divide-slate-800/60">
                ${recent.map(p => `
                    <tr class="hover:bg-slate-800/40 transition-colors group">
                        <td class="py-3 px-3">
                            <div class="flex items-center gap-2">
                                <div class="w-7 h-7 rounded-lg bg-blue-600/10 text-blue-400 border border-blue-500/20 flex items-center justify-center shrink-0">
                                    <i data-lucide="file-text" class="w-3.5 h-3.5"></i>
                                </div>
                                <span class="font-semibold text-white group-hover:text-blue-400 transition-colors">${p.name}</span>
                            </div>
                        </td>
                        <td class="py-3 px-3 text-slate-300">
                            ${p.client_name ? `<span class="flex items-center gap-1.5"><i data-lucide="user" class="w-3 h-3 text-slate-500"></i>${p.client_name}</span>` : '<span class="text-slate-500">—</span>'}
                        </td>
                        <td class="py-3 px-3 text-center">
                            <span class="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-mono bg-slate-800 text-slate-300 border border-slate-700">
                                ${p.plates_count} un
                            </span>
                        </td>
                        <td class="py-3 px-3 font-mono text-slate-300">${p.total_time_hours.toFixed(1)} h</td>
                        <td class="py-3 px-3 font-mono font-bold text-blue-400">${formatCurrency(p.final_price_to_client)}</td>
                        <td class="py-3 px-3 text-center whitespace-nowrap">
                            <span class="badge-${p.status}">
                                ${formatStatus(p.status)}
                            </span>
                        </td>
                        <td class="py-3 px-3 text-right">
                            <div class="flex items-center justify-end gap-1">
                                <button onclick="editProject(${p.id})" class="p-1.5 text-slate-400 hover:text-white hover:bg-slate-800 rounded-md transition-colors" title="Editar Orçamento">
                                    <i data-lucide="edit-3" class="w-4 h-4"></i>
                                </button>
                                <button onclick="duplicateProject(${p.id})" class="p-1.5 text-slate-400 hover:text-blue-400 hover:bg-slate-800 rounded-md transition-colors" title="Duplicar">
                                    <i data-lucide="copy" class="w-4 h-4"></i>
                                </button>
                                <button onclick="API.pdf.preview(${p.id}, 'client')" class="p-1.5 text-slate-400 hover:text-emerald-400 hover:bg-slate-800 rounded-md transition-colors" title="Visualizar Orçamento PDF">
                                    <i data-lucide="eye" class="w-4 h-4"></i>
                                </button>
                            </div>
                        </td>
                    </tr>
                `).join('')}
            </tbody>
        </table>
    `;
    refreshIcons();
}

function formatStatus(status) {
    const map = {
        'draft': 'Rascunho',
        'quoted': 'Orçado',
        'approved': 'Aprovado',
        'in_production': 'Em Produção',
        'completed': 'Concluído',
        'cancelled': 'Cancelado',
    };
    return map[status] || status;
}

// ================= PROJECTS VIEW =================

function renderProjectsTable(filterText = null, statusFilter = '') {
    const container = document.getElementById('projects-table-container');
    if (!container) return;

    let items = state.projects || [];

    // Search query filter (matches project name or client name with accent insensitivity)
    const term = (filterText !== null && filterText !== undefined ? filterText : (document.getElementById('project-search-input')?.value || '')).trim();
    if (term) {
        items = items.filter(p => 
            matchesSearch(`${p.name || ''} ${p.client_name || ''}`, term)
        );
    }

    // Status filter
    const activeStatus = statusFilter || state.projectStatusFilter || 'all';
    if (activeStatus !== 'all') {
        items = items.filter(p => p.status === activeStatus);
    }

    // Empty state
    if (items.length === 0) {
        const hasFilters = term !== '' || activeStatus !== 'all';
        container.innerHTML = `
            <div class="text-center py-12 px-4 text-slate-400">
                <div class="w-14 h-14 rounded-2xl bg-slate-800/80 text-slate-500 border border-slate-700/60 flex items-center justify-center mx-auto mb-3 shadow-inner">
                    <i data-lucide="${hasFilters ? 'search-x' : 'folder-plus'}" class="w-7 h-7"></i>
                </div>
                <h4 class="text-sm font-semibold text-white">
                    ${hasFilters ? 'Nenhum projeto encontrado' : 'Nenhum projeto cadastrado'}
                </h4>
                <p class="text-xs text-slate-400 mt-1 max-w-sm mx-auto">
                    ${hasFilters 
                        ? (term ? `Nenhum projeto encontrado para "<strong class="text-white">${term}</strong>". Tente buscar por outros termos ou limpar os filtros.` : 'Não encontramos resultados para os filtros selecionados. Tente buscar por outros termos ou limpar os filtros.')
                        : 'Comece criando seu primeiro orçamento profissional com cálculo automático de custos e margem.'}
                </p>
                <div class="mt-4 flex items-center justify-center gap-2">
                    ${hasFilters ? `
                        <button onclick="clearProjectFilters()" class="btn-secondary py-2 px-3.5 text-xs font-semibold rounded-lg transition-all">
                            Limpar Filtros
                        </button>
                    ` : ''}
                    <button onclick="openNewProject()" class="btn-primary py-2 px-3.5 text-xs font-semibold rounded-lg shadow-md shadow-blue-600/20 inline-flex items-center gap-1.5 transition-all">
                        <i data-lucide="plus" class="w-3.5 h-3.5"></i> Criar Novo Orçamento
                    </button>
                </div>
            </div>
        `;
        refreshIcons();
        return;
    }

    // Render modern SaaS Dark Mode Table
    container.innerHTML = `
        <table class="w-full text-left text-xs">
            <thead>
                <tr class="border-b border-slate-800 bg-slate-900/70 text-slate-400 uppercase tracking-wider font-semibold text-[11px]">
                    <th class="py-3 px-3 w-36 sm:w-44 lg:w-48">Projeto</th>
                    <th class="py-3 px-3 w-24 sm:w-32">Cliente</th>
                    <th class="py-3 px-3 text-center w-16">Placas</th>
                    <th class="py-3 px-3 whitespace-nowrap w-20 sm:w-24">Tempo Total</th>
                    <th class="py-3 px-3 whitespace-nowrap w-20 sm:w-24">Custo Base</th>
                    <th class="py-3 px-3 whitespace-nowrap w-24 sm:w-28">Preço Venda</th>
                    <th class="py-3 px-3 text-center whitespace-nowrap w-24 sm:w-28">Status</th>
                    <th class="py-3 px-3 text-right whitespace-nowrap w-28 sm:w-32">Ações</th>
                </tr>
            </thead>
            <tbody class="divide-y divide-slate-800/60">
                ${items.map(p => `
                    <tr class="hover:bg-slate-800/40 transition-colors group">
                        <td class="py-3 px-3 font-semibold text-white w-36 sm:w-44 lg:w-48">
                            <div class="flex items-center gap-2 min-w-0 max-w-[130px] sm:max-w-[160px] lg:max-w-[180px]">
                                <div class="w-8 h-8 rounded-lg bg-blue-600/10 text-blue-400 border border-blue-500/20 flex items-center justify-center shrink-0 group-hover:scale-105 transition-transform">
                                    <i data-lucide="box" class="w-4 h-4"></i>
                                </div>
                                <div class="min-w-0 flex-1">
                                    <p class="font-bold text-white group-hover:text-blue-400 transition-colors truncate" title="${p.name}">${p.name}</p>
                                    <p class="text-[10px] text-slate-500 font-mono">#${p.id.toString().padStart(4, '0')}</p>
                                </div>
                            </div>
                        </td>
                        <td class="py-3 px-3 text-slate-300 w-24 sm:w-32">
                            ${p.client_name ? `
                                <div class="flex items-center gap-1.5 min-w-0 max-w-[85px] sm:max-w-[110px] lg:max-w-[130px]" title="${p.client_name}">
                                    <i data-lucide="user" class="w-3.5 h-3.5 text-slate-500 shrink-0"></i>
                                    <span class="truncate">${p.client_name}</span>
                                </div>
                            ` : '<span class="text-slate-500">—</span>'}
                        </td>
                        <td class="py-3 px-3 text-center w-16">
                            <span class="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-mono bg-slate-800 text-slate-300 border border-slate-700">
                                ${p.plates_count} un
                            </span>
                        </td>
                        <td class="py-3 px-3 font-mono text-slate-300 whitespace-nowrap w-20 sm:w-24">${p.total_time_hours.toFixed(1)} h</td>
                        <td class="py-3 px-3 font-mono text-slate-400 whitespace-nowrap w-20 sm:w-24">${formatCurrency(p.base_cost)}</td>
                        <td class="py-3 px-3 font-mono font-bold text-blue-400 text-sm whitespace-nowrap w-24 sm:w-28">${formatCurrency(p.final_price_to_client)}</td>
                        <td class="py-3 px-3 text-center whitespace-nowrap w-24 sm:w-28">
                            <span class="badge-${p.status}">
                                ${formatStatus(p.status)}
                            </span>
                        </td>
                        <td class="py-3 px-3 text-right whitespace-nowrap w-28 sm:w-32">
                            <div class="flex items-center justify-end gap-0.5">
                                <button onclick="editProject(${p.id})" class="p-1 text-slate-400 hover:text-white hover:bg-slate-800 rounded-md transition-colors" title="Editar">
                                    <i data-lucide="edit-3" class="w-4 h-4"></i>
                                </button>
                                <button onclick="duplicateProject(${p.id})" class="p-1 text-slate-400 hover:text-blue-400 hover:bg-slate-800 rounded-md transition-colors" title="Duplicar">
                                    <i data-lucide="copy" class="w-4 h-4"></i>
                                </button>
                                <button onclick="API.pdf.preview(${p.id}, 'client')" class="p-1 text-slate-400 hover:text-emerald-400 hover:bg-slate-800 rounded-md transition-colors" title="Visualizar Orçamento PDF">
                                    <i data-lucide="eye" class="w-4 h-4"></i>
                                </button>
                                <button onclick="API.pdf.preview(${p.id}, 'technical')" class="p-1 text-slate-400 hover:text-purple-400 hover:bg-slate-800 rounded-md transition-colors" title="Ficha Técnica de Produção">
                                    <i data-lucide="clipboard-list" class="w-4 h-4"></i>
                                </button>
                                <button onclick="deleteProject(${p.id})" class="p-1 text-slate-400 hover:text-rose-400 hover:bg-rose-500/10 rounded-md transition-colors" title="Excluir">
                                    <i data-lucide="trash-2" class="w-4 h-4"></i>
                                </button>
                            </div>
                        </td>
                    </tr>
                `).join('')}
            </tbody>
        </table>
        <div class="px-3 py-3 bg-slate-900/50 border-t border-slate-800/80 flex items-center text-[11px] text-slate-400">
            <span>Exibindo <b>${items.length}</b> de <b>${state.projects.length}</b> projetos</span>
        </div>
    `;
    refreshIcons();
}

function filterProjects() {
    const input = document.getElementById('project-search-input');
    renderProjectsTable(input ? input.value : '', state.projectStatusFilter || 'all');
}

function setProjectStatusFilter(status) {
    state.projectStatusFilter = status;

    // Update active style on filter chips
    document.querySelectorAll('.project-filter-chip').forEach(chip => {
        const chipStatus = chip.getAttribute('data-status');
        if (chipStatus === status) {
            chip.className = 'project-filter-chip px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-all bg-blue-600/20 text-blue-400 border border-blue-500/40 shadow-sm';
        } else {
            chip.className = 'project-filter-chip px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-all bg-slate-800/60 text-slate-400 border border-slate-700/50 hover:text-white';
        }
    });

    filterProjects();
}

function clearProjectFilters() {
    const input = document.getElementById('project-search-input');
    if (input) input.value = '';
    setProjectStatusFilter('all');
}

// ================= PROJECT CALCULATOR & EDITOR =================

function openNewProject() {
    state.currentProject = null;
    state.currentPlates = [createDefaultPlate(1)];
    state.currentBOM = [];
    state.currentFailures = [];

    // Prepopulate user defaults
    const u = state.user || {};
    document.getElementById('editor-project-title').textContent = 'Novo Orçamento';
    document.getElementById('editor-project-subtitle').textContent = 'Defina placas, arquivos 3MF/G-code e parâmetros comerciais';
    document.getElementById('proj-name').value = '';
    document.getElementById('proj-client-name').value = '';
    document.getElementById('proj-client-email').value = '';
    document.getElementById('proj-client-phone').value = '';
    document.getElementById('proj-status').value = 'draft';
    document.getElementById('proj-cad-hours').value = '0';
    document.getElementById('proj-cad-rate').value = u.default_cad_rate ?? 50;
    document.getElementById('proj-post-hours').value = '0';
    document.getElementById('proj-post-rate').value = u.default_post_rate ?? 30;
    document.getElementById('proj-overhead').value = '0';
    document.getElementById('proj-margin').value = u.default_profit_margin ?? 30;
    document.getElementById('proj-tax').value = u.default_tax_rate ?? 6;
    document.getElementById('proj-discount').value = '0';
    document.getElementById('proj-shipping').value = '0';
    document.getElementById('proj-delivery-days').value = '3';
    document.getElementById('proj-payment-terms').value = '';
    document.getElementById('proj-warranty-terms').value = '';
    const defPay = (u.default_payment_terms || '').trim();
    const defWar = (u.default_warranty_terms || '').trim();
    document.getElementById('proj-payment-terms').placeholder = defPay 
        ? `Padrão da oficina: ${defPay}` 
        : 'Deixe em branco para usar o padrão da oficina';
    document.getElementById('proj-warranty-terms').placeholder = defWar 
        ? `Padrão da oficina: ${defWar}` 
        : 'Deixe em branco para usar o padrão da oficina';
    document.getElementById('proj-notes').value = '';

    renderPlates();
    renderBOM();
    recalcLiveSummary();
    navigateTo('project-editor');
}

async function editProject(id) {
    try {
        const proj = await API.projects.get(id);
        const u = state.user || {};
        state.currentProject = proj;
        state.currentPlates = (proj.plates && proj.plates.length > 0) ? proj.plates : [createDefaultPlate(1)];
        state.currentBOM = proj.bom_items || [];
        state.currentFailures = (proj.failure_logs && proj.failure_logs.length > 0) ? JSON.parse(JSON.stringify(proj.failure_logs)) : [];

        document.getElementById('editor-project-title').textContent = `Editar: ${proj.name}`;
        document.getElementById('editor-project-subtitle').textContent = `Orçamento #${proj.id.toString().padStart(4, '0')} • Cliente: ${proj.client_name || 'Não informado'}`;
        document.getElementById('proj-name').value = proj.name;
        document.getElementById('proj-client-name').value = proj.client_name || '';
        document.getElementById('proj-client-email').value = proj.client_email || '';
        document.getElementById('proj-client-phone').value = formatPhoneInput(proj.client_phone || '');
        document.getElementById('proj-status').value = proj.status || 'draft';
        document.getElementById('proj-cad-hours').value = proj.cad_hours ?? 0;
        document.getElementById('proj-cad-rate').value = proj.cad_hourly_rate ?? 50;
        document.getElementById('proj-post-hours').value = proj.post_process_hours ?? 0;
        document.getElementById('proj-post-rate').value = proj.post_process_hourly_rate ?? 30;
        document.getElementById('proj-overhead').value = proj.overhead_cost ?? 0;
        document.getElementById('proj-margin').value = proj.profit_margin_percent ?? 30;
        document.getElementById('proj-tax').value = proj.tax_rate_percent ?? 6;
        document.getElementById('proj-discount').value = proj.discount_percent ?? 0;
        document.getElementById('proj-shipping').value = proj.shipping_cost ?? 0;
        document.getElementById('proj-delivery-days').value = proj.delivery_days ?? 3;
        const defPay = (u.default_payment_terms || '').trim();
        const defWar = (u.default_warranty_terms || '').trim();
        document.getElementById('proj-payment-terms').placeholder = defPay 
            ? `Padrão da oficina: ${defPay}` 
            : 'Deixe em branco para usar o padrão da oficina';
        document.getElementById('proj-warranty-terms').placeholder = defWar 
            ? `Padrão da oficina: ${defWar}` 
            : 'Deixe em branco para usar o padrão da oficina';
        document.getElementById('proj-payment-terms').value = proj.payment_terms || '';
        document.getElementById('proj-warranty-terms').value = proj.warranty_terms || '';
        document.getElementById('proj-notes').value = proj.notes || '';

        renderPlates();
        renderBOM();
        recalcLiveSummary();
        navigateTo('project-editor');
    } catch (err) {
        showToast(err.message, 'error');
        navigateTo('projects');
    }
}

function createDefaultPlate(idx = 1) {
    const defaultPrinter = state.printers[0];
    const defaultFilament = state.filaments[0];

    return {
        name: `Placa ${idx}`,
        printer_id: defaultPrinter ? defaultPrinter.id : null,
        filament_id: defaultFilament ? defaultFilament.id : null,
        custom_printer_hourly_rate: defaultPrinter ? null : 2.50,
        custom_filament_cost_per_g: defaultFilament ? null : 0.10,
        nozzle_diameter: '0.4',
        bed_type: 'Textured PEI',
        layer_height: '0.20',
        print_time_hours: 0,
        part_weight_g: 0,
        purge_weight_g: 0,
        slicer_filament_profile: null,
        failure_margin_percent: (state.user?.default_failure_rate ?? 10),
        quantity: 1,
        parts_per_plate: 1,
        notes: '',
    };
}

function addNewPlateRow() {
    const idx = state.currentPlates.length + 1;
    state.currentPlates.push(createDefaultPlate(idx));
    renderPlates();
    recalcLiveSummary();
    const container = document.getElementById('plates-container');
    if (container && container.lastElementChild) {
        container.lastElementChild.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
}

function removePlateRow(index) {
    if (state.currentPlates.length <= 1) {
        showToast('O projeto precisa ter pelo menos uma placa.', 'info');
        return;
    }
    state.currentPlates.splice(index, 1);
    renderPlates();
    recalcLiveSummary();
}

// Issue #21: Duplicate a plate row - clones the object and inserts right after the original
function duplicatePlateRow(idx) {
    const orig = state.currentPlates[idx];
    if (!orig) return;
    const cloned = JSON.parse(JSON.stringify(orig));
    delete cloned.id;
    cloned.name = `${orig.name || 'Placa'} (Cópia)`;
    state.currentPlates.splice(idx + 1, 0, cloned);
    renderPlates();
    recalcLiveSummary();
    // Scroll to the new cloned plate
    const container = document.getElementById('plates-container');
    if (container) {
        const plateEls = container.querySelectorAll(':scope > div');
        if (plateEls[idx + 1]) {
            plateEls[idx + 1].scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
    }
    showToast('Placa duplicada com sucesso!', 'success');
}
window.duplicatePlateRow = duplicatePlateRow;

// Global alias for compatibility
window.removePlate = removePlateRow;

function updatePlateTime(idx) {
    const hElem = document.getElementById(`plate-time-h-${idx}`);
    const mElem = document.getElementById(`plate-time-m-${idx}`);
    const h = Math.max(0, parseInt(hElem?.value, 10) || 0);
    const m = Math.max(0, parseInt(mElem?.value, 10) || 0);
    state.currentPlates[idx].print_time_hours = Number((h + (m / 60)).toFixed(4));
    recalcLiveSummary();
}

function renderPlates() {
    const container = document.getElementById('plates-container');
    if (!container) return;

    container.innerHTML = state.currentPlates.map((plate, idx) => {
        const selFil = state.filaments.find(f => f.id === plate.filament_id);
        const totalMin = Math.round((plate.print_time_hours || 0) * 60);
        const timeH = Math.floor(totalMin / 60);
        const timeM = totalMin % 60;
        const nozzle = plate.nozzle_diameter || '0.4';
        const bed = plate.bed_type || 'Textured PEI';
        const layer = plate.layer_height || '0.20';

        const plateFailures = (state.currentFailures || []).filter(f => {
            if (plate.id && f.plate_id) return f.plate_id === plate.id;
            return f.plate_idx === idx;
        });

        return `
        <div class="card-dark p-5 rounded-xl space-y-4 relative group transition-all">
            <!-- Plate Header: Index, Title, Failure & Slicer Import & Delete Action -->
            <div class="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-800">
                <div class="flex items-center gap-2.5">
                    <span class="w-7 h-7 rounded-lg bg-blue-600/20 text-blue-400 font-bold text-xs flex items-center justify-center border border-blue-500/30 font-mono shadow-sm">
                        #${idx + 1}
                    </span>
                    <input type="text" value="${(plate.name || `Placa ${idx + 1}`).replace(/"/g, '&quot;')}" oninput="state.currentPlates[${idx}].name = this.value" class="px-3 py-1.5 bg-slate-800/80 border border-slate-700 rounded-lg text-xs font-semibold text-white focus:outline-none focus:border-blue-500 w-48 sm:w-56 transition-colors placeholder:text-slate-500" placeholder="Nome da Placa">
                    ${plate.quantity > 1 ? `
                        <span class="px-2 py-0.5 bg-indigo-500/20 border border-indigo-500/40 text-indigo-300 rounded-md text-[10px] font-bold font-mono flex items-center gap-1 shadow-sm" title="Esta placa será impressa ${plate.quantity} vezes no projeto">
                            <i data-lucide="layers" class="w-3 h-3 text-indigo-400"></i> ${plate.quantity}x impressões
                        </span>
                    ` : ''}
                </div>

                <div class="flex items-center gap-2">
                    <button type="button" onclick="openFailureModal(${idx})" class="px-2.5 py-1.5 bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 hover:text-rose-300 rounded-lg text-[11px] font-semibold border border-rose-500/30 hover:border-rose-500/50 flex items-center gap-1.5 transition-all shadow-sm" title="Registrar falha/refugo ocorrido nesta placa">
                        <i data-lucide="alert-triangle" class="w-3.5 h-3.5"></i> Registrar Falha
                    </button>
                    <label class="cursor-pointer px-2.5 py-1.5 bg-slate-800/80 hover:bg-slate-700 text-slate-300 hover:text-white rounded-lg text-[11px] font-medium border border-slate-700 flex items-center gap-1.5 transition-all shadow-sm" title="Carregar 3MF, Gcode ou .gcode.3mf especificamente nesta placa">
                        <i data-lucide="file-up" class="w-3.5 h-3.5 text-blue-400"></i> Importar 3MF/Gcode
                        <input type="file" accept=".3mf,.gcode,.gcode.3mf" class="hidden" onchange="handleSinglePlateFile(event, ${idx})">
                    </label>
                    <button type="button" onclick="duplicatePlateRow(${idx})" class="p-1.5 text-slate-400 hover:text-blue-400 hover:bg-blue-500/10 rounded-lg transition-colors" title="Duplicar Placa">
                        <i data-lucide="copy" class="w-4 h-4"></i>
                    </button>
                    <button type="button" onclick="removePlateRow(${idx})" class="p-1.5 text-slate-400 hover:text-red-400 hover:bg-red-500/10 rounded-lg transition-colors" title="Remover Placa">
                        <i data-lucide="trash-2" class="w-4 h-4"></i>
                    </button>
                </div>
            </div>

            <!-- Group A: Hardware & Setup Parameters -->
            <div class="bg-slate-900/40 p-3.5 rounded-xl border border-slate-800/60 space-y-3">
                <div class="flex items-center gap-2 text-[10px] font-bold text-slate-400 uppercase tracking-wider">
                    <i data-lucide="cpu" class="w-3.5 h-3.5 text-blue-400"></i> Configuração de Hardware & Setup
                </div>

                <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 items-start">
                    <!-- Printer Selector -->
                    <div class="plate-field-col">
                        <div class="plate-label-slot flex items-start justify-between gap-1 mb-1"><label class="text-[11px] font-medium text-slate-300 leading-tight">Impressora</label></div>
                        <select onchange="updatePlatePrinter(${idx}, this.value)" class="w-full px-2.5 py-1.5 bg-slate-800 border border-slate-700 rounded-lg text-xs text-white focus:outline-none focus:border-blue-500">
                            <option value="">Personalizada (Manual)</option>
                            ${state.printers.map(p => `
                                <option value="${p.id}" ${plate.printer_id === p.id ? 'selected' : ''}>
                                    ${p.name} (R$ ${p.machine_hourly_rate.toFixed(2)}/h)
                                </option>
                            `).join('')}
                        </select>
                        ${!plate.printer_id ? `
                            <div class="mt-1.5 flex items-center gap-1.5 bg-slate-800/60 p-1.5 rounded-lg border border-slate-700/60">
                                <span class="text-[10px] text-amber-400 font-medium">Taxa manual:</span>
                                <span class="text-[10px] text-slate-400">R$</span>
                                <input type="number" step="any" min="0" value="${plate.custom_printer_hourly_rate ?? 2.50}" oninput="state.currentPlates[${idx}].custom_printer_hourly_rate = parseLocaleFloat(this.value, 0); recalcLiveSummary();" class="w-20 px-1.5 py-0.5 bg-slate-900 border border-amber-500/40 rounded text-xs text-white font-medium focus:outline-none focus:border-amber-400 font-numeric" placeholder="2.50">
                                <span class="text-[10px] text-slate-400">/h</span>
                            </div>
                        ` : ''}
                    </div>

                    <!-- Filament Selector with Custom Dropdown -->
                    <div class="plate-field-col">
                        <div class="plate-label-slot flex items-start justify-between gap-1 mb-1 w-full">
                            <div class="flex items-center gap-1.5 min-w-0">
                                <label class="text-[11px] font-medium text-slate-300 leading-tight shrink-0">Filamento</label>
                                ${plate.slicer_filament_profile ? `
                                    <span class="info-icon text-slate-400 hover:text-blue-400 transition-colors shrink-0 cursor-help" data-tooltip="Fatiado com: ${cleanFilamentProfileName(plate.slicer_filament_profile).replace(/"/g, '&quot;')}">
                                        <i data-lucide="help-circle" class="w-3.5 h-3.5"></i>
                                    </span>
                                ` : ''}
                            </div>
                            ${selFil ? `<span class="flex items-center gap-1 text-[10px] text-slate-400 font-normal shrink-0 max-w-[55%] truncate" title="${selFil.material} ${selFil.color || ''}"><span class="w-2 h-2 rounded-full inline-block border border-slate-600 shadow-sm shrink-0" style="background-color: ${selFil.color_hex || '#10b981'};"></span> <span class="truncate">${selFil.material} ${selFil.color || ''}</span></span>` : ''}
                        </div>
                        <div class="relative filament-dropdown-container" id="plate-filament-container-${idx}">
                            <!-- Trigger Button -->
                            <button type="button"
                                id="plate-filament-btn-${idx}"
                                onclick="togglePlateFilamentDropdown(${idx}, event)"
                                class="filament-dropdown-trigger w-full flex items-center justify-between gap-2 px-2.5 py-1.5 bg-slate-800 hover:bg-slate-750 border border-slate-700 hover:border-slate-600 rounded-lg text-xs text-white focus:outline-none focus:border-blue-500 transition-colors text-left cursor-pointer min-h-[34px] shadow-sm"
                                aria-haspopup="listbox"
                                aria-expanded="false"
                                title="${selFil ? selFil.name.replace(/"/g, '&quot;') : 'Personalizado (Manual)'}"
                            >
                                <div class="flex items-center gap-2 min-w-0 flex-1">
                                    ${selFil ? `
                                        <span class="w-3 h-3 rounded-full border border-white/20 shrink-0 shadow-sm" style="background-color: ${selFil.color_hex || '#10b981'};"></span>
                                        <span class="truncate font-medium text-slate-200">${selFil.name}</span>
                                    ` : `
                                        <span class="w-3 h-3 rounded-full border border-dashed border-slate-400 bg-slate-700/60 shrink-0"></span>
                                        <span class="truncate font-medium text-slate-300">Personalizado (Manual)</span>
                                    `}
                                </div>
                                <i data-lucide="chevron-down" class="w-3.5 h-3.5 text-slate-400 transition-transform duration-200 shrink-0 filament-chevron"></i>
                            </button>

                            <!-- Custom Dropdown Menu (Option B - sem badge de material, sem preço) -->
                            <div id="plate-filament-menu-${idx}"
                                onwheel="handleFilamentDropdownWheel(event)"
                                class="filament-dropdown-menu hidden absolute top-full left-0 right-0 mt-1 z-50 bg-slate-900/95 backdrop-blur-md border border-slate-700/80 rounded-xl shadow-2xl overflow-hidden"
                                role="listbox"
                            >
                                <div class="max-h-56 overflow-y-auto p-1.5 space-y-0.5 custom-scrollbar">
                                    <!-- Option Personalizado (Manual) -->
                                    <button type="button"
                                        onclick="choosePlateFilament(${idx}, '', event)"
                                        class="filament-dropdown-item w-full flex items-center justify-between gap-2.5 px-3 py-2 rounded-lg text-xs transition-colors cursor-pointer text-left ${!plate.filament_id ? 'bg-blue-600/15 text-blue-400 font-medium' : 'text-slate-300 hover:bg-slate-800 hover:text-white'}"
                                        role="option"
                                        aria-selected="${!plate.filament_id ? 'true' : 'false'}"
                                    >
                                        <div class="flex items-center gap-2.5 min-w-0 flex-1">
                                            <span class="w-3.5 h-3.5 rounded-full border border-dashed border-slate-400 bg-slate-700/60 shrink-0"></span>
                                            <span class="truncate">Personalizado (Manual)</span>
                                        </div>
                                        ${!plate.filament_id ? '<i data-lucide="check" class="w-3.5 h-3.5 text-blue-400 shrink-0"></i>' : ''}
                                    </button>

                                    ${state.filaments && state.filaments.length > 0 ? `
                                        <div class="my-1 border-t border-slate-800/80"></div>
                                        ${state.filaments.map(f => {
                                            const isSelected = String(plate.filament_id) === String(f.id);
                                            return `
                                            <button type="button"
                                                onclick="choosePlateFilament(${idx}, '${f.id}', event)"
                                                class="filament-dropdown-item w-full flex items-center justify-between gap-2.5 px-3 py-2 rounded-lg text-xs transition-colors cursor-pointer text-left ${isSelected ? 'bg-blue-600/15 text-blue-400 font-medium' : 'text-slate-300 hover:bg-slate-800 hover:text-white'}"
                                                role="option"
                                                aria-selected="${isSelected ? 'true' : 'false'}"
                                                title="${f.name.replace(/"/g, '&quot;')}"
                                            >
                                                <div class="flex items-center gap-2.5 min-w-0 flex-1">
                                                    <span class="w-3.5 h-3.5 rounded-full border border-white/20 shrink-0 shadow-sm" style="background-color: ${f.color_hex || '#10b981'};"></span>
                                                    <span class="truncate">${f.name}</span>
                                                </div>
                                                ${isSelected ? '<i data-lucide="check" class="w-3.5 h-3.5 text-blue-400 shrink-0"></i>' : ''}
                                            </button>
                                            `;
                                        }).join('')}
                                    ` : ''}
                                </div>
                            </div>
                        </div>
                        ${!plate.filament_id ? `
                            <div class="mt-1.5 flex items-center gap-1.5 bg-slate-800/60 p-1.5 rounded-lg border border-slate-700/60">
                                <span class="text-[10px] text-amber-400 font-medium">Custo manual:</span>
                                <span class="text-[10px] text-slate-400">R$</span>
                                <input type="number" step="any" min="0" value="${plate.custom_filament_cost_per_g ?? 0.10}" oninput="state.currentPlates[${idx}].custom_filament_cost_per_g = parseLocaleFloat(this.value, 0); recalcLiveSummary();" class="w-20 px-1.5 py-0.5 bg-slate-900 border border-amber-500/40 rounded text-xs text-white font-medium focus:outline-none focus:border-amber-400 font-numeric" placeholder="0.10">
                                <span class="text-[10px] text-slate-400">/g</span>
                            </div>
                        ` : ''}
                    </div>
                </div>
            </div>

            <!-- Group B: Slicer & Physical Parameters -->
            <div class="bg-slate-900/40 p-3.5 rounded-xl border border-slate-800/60 space-y-3">
                <div class="flex items-center gap-2 text-[10px] font-bold text-slate-400 uppercase tracking-wider">
                    <i data-lucide="sliders" class="w-3.5 h-3.5 text-indigo-400"></i> Parâmetros do Fatiador & Físicos
                </div>

                <div class="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-5 gap-3 plate-grid-aligned items-stretch">
                    <!-- Print Time Dual Input (Hours & Minutes) -->
                    <div class="col-span-2 plate-field-col flex flex-col justify-end h-full" style="display: flex; flex-direction: column; justify-content: flex-end; height: 100%;">
                        <div class="plate-label-slot min-h-[30px] flex flex-col justify-end gap-1 mb-1" style="min-height: 30px; display: flex; flex-direction: column; justify-content: flex-end; margin-bottom: 0.25rem;">
                            <label class="text-[10px] font-medium text-slate-400 leading-tight">Tempo (h : min)</label>
                        </div>
                        <div class="flex items-center gap-1 mt-auto h-[34px]" style="margin-top: auto;">
                            <div class="relative flex-1 h-full">
                                <input type="number" min="0" step="1" id="plate-time-h-${idx}" value="${timeH}" placeholder="0" oninput="updatePlateTime(${idx})" class="w-full h-full pl-2 pr-4 py-1.5 bg-slate-800 border border-slate-700 rounded-lg text-xs text-white text-center font-numeric focus:outline-none focus:border-blue-500" title="Horas">
                                <span class="absolute right-1.5 top-2 text-[10px] text-slate-400 pointer-events-none">h</span>
                            </div>
                            <span class="text-slate-500 font-bold">:</span>
                            <div class="relative flex-1 h-full">
                                <input type="number" min="0" max="59" step="1" id="plate-time-m-${idx}" value="${timeM}" placeholder="0" oninput="updatePlateTime(${idx})" class="w-full h-full pl-2 pr-4 py-1.5 bg-slate-800 border border-slate-700 rounded-lg text-xs text-white text-center font-numeric focus:outline-none focus:border-blue-500" title="Minutos">
                                <span class="absolute right-1.5 top-2 text-[10px] text-slate-400 pointer-events-none">m</span>
                            </div>
                        </div>
                    </div>

                    <!-- Total Filament Used Weight -->
                    <div class="col-span-1 plate-field-col flex flex-col justify-end h-full" style="display: flex; flex-direction: column; justify-content: flex-end; height: 100%;">
                        <div class="plate-label-slot min-h-[30px] flex flex-col justify-end gap-1 mb-1" style="min-height: 30px; display: flex; flex-direction: column; justify-content: flex-end; margin-bottom: 0.25rem;">
                            <label class="text-[10px] font-medium text-slate-400 leading-tight">Filamento usado (g)</label>
                        </div>
                        <input type="number" step="any" min="0" value="${plate.part_weight_g}" oninput="state.currentPlates[${idx}].part_weight_g = parseLocaleFloat(this.value, 0); recalcLiveSummary();" class="w-full h-[34px] px-2.5 py-1.5 bg-slate-800 border border-slate-700 rounded-lg text-xs text-white font-numeric focus:outline-none focus:border-blue-500 mt-auto" style="margin-top: auto;" placeholder="0">
                    </div>

                    <!-- Failure Margin -->
                    <div class="col-span-1 plate-field-col flex flex-col justify-end h-full" style="display: flex; flex-direction: column; justify-content: flex-end; height: 100%;">
                        <div class="plate-label-slot min-h-[30px] flex flex-col justify-end gap-1 mb-1" style="min-height: 30px; display: flex; flex-direction: column; justify-content: flex-end; margin-bottom: 0.25rem;">
                            <label class="text-[10px] font-medium text-slate-400 leading-tight">Falha (%)</label>
                        </div>
                        <input type="number" step="any" min="0" value="${plate.failure_margin_percent}" oninput="state.currentPlates[${idx}].failure_margin_percent = parseLocaleFloat(this.value, 0); recalcLiveSummary();" class="w-full h-[34px] px-2.5 py-1.5 bg-slate-800 border border-slate-700 rounded-lg text-xs text-white font-numeric focus:outline-none focus:border-blue-500 mt-auto" style="margin-top: auto;" placeholder="10">
                    </div>

                    <!-- Quantity -->
                    <div class="col-span-1 plate-field-col flex flex-col justify-end h-full" style="display: flex; flex-direction: column; justify-content: flex-end; height: 100%;">
                        <div class="plate-label-slot min-h-[30px] flex flex-col justify-end gap-1 mb-1" style="min-height: 30px; display: flex; flex-direction: column; justify-content: flex-end; margin-bottom: 0.25rem;">
                            <div class="flex items-center justify-between w-full">
                                <label class="text-[10px] font-medium text-slate-400 leading-tight">Qtd Cópias</label>
                                <button type="button" onclick="openPlateBatchModal(${idx})" class="flex items-center gap-0.5 text-[9px] text-indigo-400 hover:text-indigo-300 bg-indigo-500/10 hover:bg-indigo-500/20 px-1 py-0.5 rounded border border-indigo-500/30 transition-all font-semibold" title="Calcular cópias por lote do cliente">
                                    <i data-lucide="calculator" class="w-2.5 h-2.5"></i> Lote
                                </button>
                            </div>
                        </div>
                        <input type="number" step="1" min="1" value="${plate.quantity}" oninput="state.currentPlates[${idx}].quantity = parseInt(this.value, 10) || 1; recalcLiveSummary();" class="w-full h-[34px] px-2.5 py-1.5 bg-slate-800 border border-slate-700 rounded-lg text-xs text-white font-bold font-numeric text-center focus:outline-none focus:border-blue-500 mt-auto" style="margin-top: auto;" placeholder="1">
                    </div>
                </div>
            </div>

            <!-- Plate Failure Logs History (if any) -->
            ${plateFailures.length > 0 ? `
            <div class="bg-rose-950/20 border border-rose-500/30 rounded-xl p-3 space-y-2">
                <div class="flex items-center justify-between text-xs">
                    <span class="flex items-center gap-1.5 text-rose-400 font-semibold text-[11px]">
                        <i data-lucide="alert-octagon" class="w-3.5 h-3.5 text-rose-400"></i>
                        Falhas Registradas nesta Placa (${plateFailures.length})
                    </span>
                    <span class="text-[11px] text-rose-300 font-mono font-medium">
                        Perda total: ${formatCurrency(plateFailures.reduce((acc, pf) => acc + (calculateLocalFailureCost(pf, plate).total_cost || 0), 0))}
                    </span>
                </div>
                <div class="space-y-1.5">
                    ${plateFailures.map((pf) => {
                        const globalFIdx = state.currentFailures.indexOf(pf);
                        const costInfo = calculateLocalFailureCost(pf, plate);
                        return `
                        <div class="flex flex-wrap items-center justify-between gap-2 bg-slate-900/60 p-2 rounded-lg border border-rose-500/20 text-xs">
                            <div class="flex items-center gap-2">
                                <span class="px-2 py-0.5 rounded text-[10px] font-semibold bg-rose-500/20 text-rose-300 border border-rose-500/30">
                                    ${getReasonLabel(pf.reason)}
                                </span>
                                <span class="text-slate-300 font-mono text-[11px]">
                                    ${(pf.lost_filament_weight_g || 0).toFixed(1)}g | ${(pf.lost_time_hours || 0).toFixed(1)}h
                                </span>
                                ${pf.reprinted ? '<span class="text-[10px] text-amber-400 bg-amber-500/10 px-1.5 py-0.5 rounded border border-amber-500/20">Reimpressão</span>' : ''}
                                ${pf.charged_to_client ? '<span class="text-[10px] text-blue-400 bg-blue-500/10 px-1.5 py-0.5 rounded border border-blue-500/20">Cobrado do cliente</span>' : '<span class="text-[10px] text-slate-400 bg-slate-800 px-1.5 py-0.5 rounded">Absorvido</span>'}
                            </div>
                            <div class="flex items-center gap-3">
                                <span class="font-bold text-rose-400 font-mono text-xs">
                                    - ${formatCurrency(costInfo.total_cost || 0)}
                                </span>
                                <button type="button" onclick="deleteFailureLog(${idx}, '${pf.id || ''}', ${globalFIdx})" class="text-slate-400 hover:text-red-400 p-1 rounded transition-colors" title="Excluir Registro de Falha">
                                    <i data-lucide="trash-2" class="w-3.5 h-3.5"></i>
                                </button>
                            </div>
                            ${pf.reason_notes ? `<div class="w-full text-[10px] text-slate-400 italic pl-1 border-l-2 border-slate-700">${escapeHtml(pf.reason_notes)}</div>` : ''}
                        </div>
                        `;
                    }).join('')}
                </div>
            </div>
            ` : ''}

            <!-- Single Plate Subtotal Summary Pill -->
            <div class="flex flex-wrap items-center justify-between gap-2 pt-2 px-1 border-t border-slate-800/80 text-xs">
                <div class="flex items-center gap-2 text-slate-400">
                    <span class="inline-block w-2 h-2 rounded-full bg-blue-500 animate-pulse"></span>
                    <span id="plate-summary-text-${idx}" class="text-[11px] text-slate-400 font-mono">Calculando custo da placa...</span>
                </div>
                <div class="flex items-center gap-1.5 bg-blue-950/40 border border-blue-500/30 px-3 py-1 rounded-lg">
                    <span class="text-[10px] text-blue-400 uppercase font-semibold">Custo da Placa:</span>
                    <span class="font-bold text-white font-numeric text-xs" id="plate-cost-${idx}">R$ 0,00</span>
                </div>
            </div>
        </div>
        `;
    }).join('');

    refreshIcons();
}

function updatePlatePrinter(idx, val) {
    state.currentPlates[idx].printer_id = val ? parseInt(val, 10) : null;
    if (state.currentPlates[idx].printer_id) {
        state.currentPlates[idx].custom_printer_hourly_rate = null;
    } else {
        if (state.currentPlates[idx].custom_printer_hourly_rate == null) {
            state.currentPlates[idx].custom_printer_hourly_rate = 2.50;
        }
    }
    renderPlates();
    recalcLiveSummary();
}

function updatePlateFilament(idx, val) {
    state.currentPlates[idx].filament_id = val ? parseInt(val, 10) : null;
    if (state.currentPlates[idx].filament_id) {
        state.currentPlates[idx].custom_filament_cost_per_g = null;
    } else {
        if (state.currentPlates[idx].custom_filament_cost_per_g == null) {
            state.currentPlates[idx].custom_filament_cost_per_g = 0.10;
        }
    }
    renderPlates();
    recalcLiveSummary();
}

function handleFilamentDropdownWheel(e) {
    if (e.ctrlKey || e.metaKey || e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;
    e.stopPropagation();
    if (typeof e.preventDefault === 'function') {
        e.preventDefault();
    }

    const scrollContainer = e.currentTarget.querySelector('.overflow-y-auto') || e.currentTarget;
    if (!scrollContainer) return;

    const maxScroll = (scrollContainer.scrollHeight || 0) - (scrollContainer.clientHeight || 0);
    if (maxScroll <= 0) return;

    if (!scrollContainer._smoothState) {
        scrollContainer._smoothState = {
            targetY: scrollContainer.scrollTop || 0,
            currentY: scrollContainer.scrollTop || 0,
            isRunning: false,
            animId: null
        };

        scrollContainer.addEventListener('scroll', () => {
            if (!scrollContainer._smoothState.isRunning) {
                scrollContainer._smoothState.currentY = scrollContainer.scrollTop;
                scrollContainer._smoothState.targetY = scrollContainer.scrollTop;
            }
        }, { passive: true });
    }

    const sState = scrollContainer._smoothState;

    if (!sState.isRunning) {
        sState.currentY = scrollContainer.scrollTop;
        sState.targetY = scrollContainer.scrollTop;
    }

    let delta = e.deltaY;
    if (e.deltaMode === 1) delta *= 33; // Line delta
    else if (e.deltaMode === 2) delta *= (scrollContainer.clientHeight || 200); // Page delta

    sState.targetY = Math.max(0, Math.min(maxScroll, sState.targetY + delta));

    if (!sState.isRunning) {
        sState.isRunning = true;

        function step() {
            const diff = sState.targetY - sState.currentY;
            if (Math.abs(diff) < 0.75) {
                sState.currentY = sState.targetY;
                scrollContainer.scrollTop = Math.round(sState.currentY);
                sState.isRunning = false;
                sState.animId = null;
                return;
            }

            // Snappy momentum easing (0.18) for buttery-smooth fluid scrolling
            sState.currentY += diff * 0.18;
            scrollContainer.scrollTop = Math.round(sState.currentY);
            sState.animId = requestAnimationFrame(step);
        }

        sState.animId = requestAnimationFrame(step);
    }
}

function togglePlateFilamentDropdown(idx, event) {
    if (event) {
        event.stopPropagation();
    }
    const menu = document.getElementById(`plate-filament-menu-${idx}`);
    const btn = document.getElementById(`plate-filament-btn-${idx}`);
    if (!menu) return;

    const isCurrentlyOpen = !menu.classList.contains('hidden');
    closeAllFilamentDropdowns();

    if (!isCurrentlyOpen) {
        menu.classList.remove('hidden');
        if (!menu._hasWheelHandler) {
            menu._hasWheelHandler = true;
            menu.addEventListener('wheel', handleFilamentDropdownWheel, { passive: false });
        }
        const scrollContainer = menu.querySelector('.overflow-y-auto') || menu;
        if (scrollContainer && scrollContainer._smoothState) {
            if (scrollContainer._smoothState.animId) {
                cancelAnimationFrame(scrollContainer._smoothState.animId);
            }
            scrollContainer._smoothState.isRunning = false;
            scrollContainer._smoothState.currentY = scrollContainer.scrollTop;
            scrollContainer._smoothState.targetY = scrollContainer.scrollTop;
        }
        const card = menu.closest('.card-dark');
        if (card) card.style.zIndex = '40';
        if (btn) {
            btn.setAttribute('aria-expanded', 'true');
            const chevron = btn.querySelector('.filament-chevron');
            if (chevron) chevron.classList.add('rotate-180');
        }
        if (window.lucide) {
            window.lucide.createIcons();
        }
    }
}

function closeAllFilamentDropdowns() {
    document.querySelectorAll('.filament-dropdown-menu').forEach(menu => {
        menu.classList.add('hidden');
        const scrollContainer = menu.querySelector('.overflow-y-auto') || menu;
        if (scrollContainer && scrollContainer._smoothState && scrollContainer._smoothState.animId) {
            cancelAnimationFrame(scrollContainer._smoothState.animId);
            scrollContainer._smoothState.isRunning = false;
        }
    });
    document.querySelectorAll('#plates-container .card-dark').forEach(card => {
        card.style.zIndex = '';
    });
    document.querySelectorAll('.filament-dropdown-trigger').forEach(btn => {
        btn.setAttribute('aria-expanded', 'false');
        const chevron = btn.querySelector('.filament-chevron');
        if (chevron) chevron.classList.remove('rotate-180');
    });
}

function choosePlateFilament(idx, val, event) {
    if (event) {
        event.stopPropagation();
    }
    closeAllFilamentDropdowns();
    updatePlateFilament(idx, val);
}

window.togglePlateFilamentDropdown = togglePlateFilamentDropdown;
window.closeAllFilamentDropdowns = closeAllFilamentDropdowns;
window.choosePlateFilament = choosePlateFilament;
window.handleFilamentDropdownWheel = handleFilamentDropdownWheel;

// ================= BOM (BILL OF MATERIALS) INSUMOS MANAGER =================

function createDefaultBOM() {
    return {
        name: 'Parafuso M3x12 Inox',
        category: 'Fixadores',
        quantity: 4,
        unit_cost: 0.50,
        notes: '',
    };
}

function addNewBomRow() {
    state.currentBOM.push(createDefaultBOM());
    renderBOM();
    recalcLiveSummary();
}

function removeBomRow(index) {
    state.currentBOM.splice(index, 1);
    renderBOM();
    recalcLiveSummary();
}

// Casing aliases to ensure total runtime resilience
window.addNewBOMRow = addNewBomRow;
window.removeBOMRow = removeBomRow;

function renderBOM() {
    const container = document.getElementById('bom-container');
    if (!container) return;

    if (!state.currentBOM || state.currentBOM.length === 0) {
        container.innerHTML = `
            <div class="p-6 rounded-xl bg-slate-900/40 border border-dashed border-slate-800/80 text-center flex flex-col items-center justify-center space-y-2">
                <div class="w-10 h-10 rounded-full bg-slate-800/60 border border-slate-700/60 flex items-center justify-center text-slate-400">
                    <i data-lucide="package-plus" class="w-5 h-5 text-blue-400/80"></i>
                </div>
                <p class="text-xs font-semibold text-slate-200">Nenhum componente ou insumo adicional cadastrado.</p>
                <p class="text-[11px] text-slate-400 max-w-sm">Adicione parafusos, insertos de latão, ímãs, rolamentos ou embalagens para cálculo automático no custo base.</p>
                <button type="button" onclick="addNewBomRow()" class="mt-2 py-1.5 px-3 bg-blue-600/10 hover:bg-blue-600/20 text-blue-400 border border-blue-500/30 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors">
                    <i data-lucide="plus" class="w-3.5 h-3.5"></i> Adicionar Primeiro Insumo
                </button>
            </div>
        `;
        refreshIcons();
        return;
    }

    container.innerHTML = `
        <div class="space-y-2">
            <!-- Header Labels (Desktop Table Columns) -->
            <div class="hidden sm:grid sm:grid-cols-12 gap-3 px-3 py-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-400 border-b border-slate-800/60">
                <div class="col-span-4">Descrição do Componente</div>
                <div class="col-span-2">Categoria</div>
                <div class="col-span-2 text-center">Qtd</div>
                <div class="col-span-2 text-right">Custo Unit. (R$)</div>
                <div class="col-span-1 text-right">Subtotal</div>
                <div class="col-span-1 text-center">Ações</div>
            </div>
            <!-- Dynamic Insumo Rows -->
            ${state.currentBOM.map((item, idx) => `
                <div class="grid grid-cols-1 sm:grid-cols-12 gap-2 sm:gap-3 p-3 bg-slate-900/70 hover:bg-slate-900/95 border border-slate-800/80 hover:border-slate-700 rounded-lg items-center text-xs transition-all shadow-sm">
                    <!-- Item Description -->
                    <div class="sm:col-span-4">
                        <label class="block sm:hidden text-[10px] text-slate-400 mb-1">Item / Descrição</label>
                        <input type="text" value="${(item.name || '').replace(/"/g, '&quot;')}" oninput="state.currentBOM[${idx}].name = this.value" placeholder="Item (ex: Parafuso M3)" class="w-full px-2.5 py-1.5 bg-slate-800 border border-slate-700 rounded-md text-white text-xs placeholder:text-slate-500 focus:outline-none focus:border-blue-500 transition-colors">
                    </div>

                    <!-- Category Select -->
                    <div class="sm:col-span-2">
                        <label class="block sm:hidden text-[10px] text-slate-400 mb-1">Categoria</label>
                        <select onchange="state.currentBOM[${idx}].category = this.value" class="w-full px-2.5 py-1.5 bg-slate-800 border border-slate-700 rounded-md text-white text-xs focus:outline-none focus:border-blue-500 transition-colors">
                            <option value="Fixadores" ${item.category === 'Fixadores' ? 'selected' : ''}>Fixadores</option>
                            <option value="Insertos" ${item.category === 'Insertos' ? 'selected' : ''}>Insertos</option>
                            <option value="Eletrônica" ${item.category === 'Eletrônica' ? 'selected' : ''}>Eletrônica</option>
                            <option value="Embalagem" ${item.category === 'Embalagem' ? 'selected' : ''}>Embalagem</option>
                            <option value="Outros" ${item.category === 'Outros' ? 'selected' : ''}>Outros</option>
                        </select>
                    </div>

                    <!-- Quantity Input (min=1 step=1) -->
                    <div class="sm:col-span-2">
                        <label class="block sm:hidden text-[10px] text-slate-400 mb-1">Quantidade</label>
                        <input type="number" min="1" step="1" value="${item.quantity || 1}" oninput="state.currentBOM[${idx}].quantity = Math.max(1, parseInt(this.value, 10) || 1); recalcLiveSummary();" placeholder="Qtd" class="w-full px-2 py-1.5 bg-slate-800 border border-slate-700 rounded-md text-white text-xs text-center font-bold font-mono focus:outline-none focus:border-blue-500 transition-colors">
                    </div>

                    <!-- Unit Cost (CRITICAL CONTRACT: placeholder="R$ Unit" min="0" step="any") -->
                    <div class="sm:col-span-2">
                        <label class="block sm:hidden text-[10px] text-slate-400 mb-1">Custo Unitário</label>
                        <div class="relative flex items-center">
                            <span class="absolute left-2 text-[11px] font-mono text-slate-500 pointer-events-none select-none">R$</span>
                            <input type="number" min="0" step="any" value="${item.unit_cost ?? 0}" oninput="state.currentBOM[${idx}].unit_cost = Math.max(0, parseLocaleFloat(this.value, 0)); recalcLiveSummary();" placeholder="R$ Unit" class="w-full pl-7 pr-2 py-1.5 bg-slate-800 border border-slate-700 rounded-md text-white text-xs text-right font-mono focus:outline-none focus:border-blue-500 transition-colors">
                        </div>
                    </div>

                    <!-- Subtotal (CRITICAL CONTRACT: id="bom-subtotal-${idx}") -->
                    <div class="sm:col-span-1 text-right font-mono font-bold text-white text-xs py-1" id="bom-subtotal-${idx}">
                        ${formatCurrency((item.quantity || 1) * (item.unit_cost || 0))}
                    </div>

                    <!-- Delete Button Action -->
                    <div class="sm:col-span-1 flex justify-center items-center pt-1 sm:pt-0">
                        <button type="button" onclick="removeBomRow(${idx})" class="p-1.5 text-slate-400 hover:text-red-400 hover:bg-red-500/10 rounded-md transition-all" title="Remover Insumo">
                            <i data-lucide="trash-2" class="w-3.5 h-3.5"></i>
                        </button>
                    </div>
                </div>
            `).join('')}
        </div>
    `;

    refreshIcons();
}

// ================= REAL-TIME CLIENT-SIDE FINANCIAL CALCULATION =================

function recalcLiveSummary() {
    const printersMap = {};
    state.printers.forEach(p => { printersMap[p.id] = p; });

    const filamentsMap = {};
    state.filaments.forEach(f => { filamentsMap[f.id] = f; });

    let totalPlatesCost = 0;
    let totalMaterialCost = 0;
    let totalMachineCost = 0;
    let totalTimeHours = 0;
    let totalWeightGrams = 0;

    // 1. Plates math
    state.currentPlates.forEach((plate, idx) => {
        const printer = plate.printer_id ? printersMap[plate.printer_id] : null;
        const filament = plate.filament_id ? filamentsMap[plate.filament_id] : null;

        // Cost per gram
        let costPerGram = 0;
        if (filament && filament.spool_weight_g > 0) {
            costPerGram = filament.spool_price / filament.spool_weight_g;
        } else if (plate.custom_filament_cost_per_g != null) {
            costPerGram = parseLocaleFloat(plate.custom_filament_cost_per_g, 0);
        } else {
            costPerGram = 0.09; // fallback standard PLA
        }

        // Machine rate
        let machineHourlyRate = 0;
        if (printer) {
            machineHourlyRate = printer.machine_hourly_rate ?? 2.0;
        } else if (plate.custom_printer_hourly_rate != null) {
            machineHourlyRate = parseLocaleFloat(plate.custom_printer_hourly_rate, 0);
        } else {
            machineHourlyRate = 2.0; // fallback standard rate
        }

        const qty = plate.quantity || 1;
        const printTime = plate.print_time_hours || 0;
        const rawWeight = (plate.part_weight_g || 0) + (plate.purge_weight_g || 0);
        const failureFactor = 1.0 + ((plate.failure_margin_percent || 0) / 100);
        const effectiveWeight = rawWeight * failureFactor;

        const unitMaterialCost = effectiveWeight * costPerGram;
        const unitMachineCost = printTime * machineHourlyRate;
        const unitTotalCost = unitMaterialCost + unitMachineCost;

        const plateTotalCost = unitTotalCost * qty;
        totalPlatesCost += plateTotalCost;
        totalMaterialCost += unitMaterialCost * qty;
        totalMachineCost += unitMachineCost * qty;
        totalTimeHours += printTime * qty;
        totalWeightGrams += rawWeight * qty;

        // Update single plate cost pill
        const costEl = document.getElementById(`plate-cost-${idx}`);
        const sumTextEl = document.getElementById(`plate-summary-text-${idx}`);
        if (costEl) costEl.textContent = formatCurrency(plateTotalCost);
        if (sumTextEl) {
            sumTextEl.textContent = `${qty}x • ${(printTime * qty).toFixed(1)}h • ${(rawWeight * qty).toFixed(1)}g (Mat: ${formatCurrency(unitMaterialCost * qty)} + Máq: ${formatCurrency(unitMachineCost * qty)})`;
        }
    });

    // 2. BOM Items math
    let totalBOMCost = 0;
    state.currentBOM.forEach((item, idx) => {
        const qty = Math.max(1, item.quantity || 1);
        const unit = Math.max(0, item.unit_cost || 0);
        const subtotal = qty * unit;
        totalBOMCost += subtotal;
        const subEl = document.getElementById(`bom-subtotal-${idx}`);
        if (subEl) subEl.textContent = formatCurrency(subtotal);
    });

    // 3. Labor costs
    const cadHours = parseLocaleFloat(document.getElementById('proj-cad-hours')?.value, 0);
    const cadRate = parseLocaleFloat(document.getElementById('proj-cad-rate')?.value, 50);
    const cadCost = cadHours * cadRate;

    const postHours = parseLocaleFloat(document.getElementById('proj-post-hours')?.value, 0);
    const postRate = parseLocaleFloat(document.getElementById('proj-post-rate')?.value, 30);
    const postCost = postHours * postRate;

    const totalLaborCost = cadCost + postCost;

    // 4. Overhead & Base Cost
    const overheadCost = parseLocaleFloat(document.getElementById('proj-overhead')?.value, 0);
    const baseCost = totalPlatesCost + totalBOMCost + totalLaborCost + overheadCost;

    // 5. Pricing, Margins, Taxes
    const marginPercent = parseLocaleFloat(document.getElementById('proj-margin')?.value, 30);
    const taxPercent = Math.min(99, parseLocaleFloat(document.getElementById('proj-tax')?.value, 0));
    const discountPercent = Math.min(100, parseLocaleFloat(document.getElementById('proj-discount')?.value, 0));
    const shippingCost = parseLocaleFloat(document.getElementById('proj-shipping')?.value, 0);

    const taxDivisor = Math.max(0.01, 1.0 - (taxPercent / 100.0));
    const suggestedPrice = baseCost > 0 ? ((baseCost * (1.0 + (marginPercent / 100.0))) / taxDivisor) : 0;

    const discountAmount = suggestedPrice * (discountPercent / 100.0);
    const subtotalAfterDiscount = suggestedPrice - discountAmount;
    const taxAmount = subtotalAfterDiscount * (taxPercent / 100.0);
    const netRevenue = subtotalAfterDiscount - taxAmount;
    const netProfit = netRevenue - baseCost;
    const effectiveMarginPercent = baseCost > 0 ? (netProfit / baseCost * 100.0) : 0;
    const finalPriceToClient = subtotalAfterDiscount + shippingCost;

    // Update Live Summary DOM
    setText('live-weight', `${totalWeightGrams.toFixed(1)} g`);
    setText('live-time', `${totalTimeHours.toFixed(1)} h`);
    setText('live-material-cost', formatCurrency(totalMaterialCost));
    setText('live-machine-cost', formatCurrency(totalMachineCost));
    setText('live-bom-cost', formatCurrency(totalBOMCost));
    setText('live-labor-cost', formatCurrency(totalLaborCost));
    setText('live-overhead-cost', formatCurrency(overheadCost));
    setText('live-base-cost', formatCurrency(baseCost));
    setText('live-suggested-price', formatCurrency(suggestedPrice));
    setText('live-discount-amount', `- ${formatCurrency(discountAmount)}`);
    setText('live-shipping-amount', `+ ${formatCurrency(shippingCost)}`);
    setText('live-tax-amount', formatCurrency(taxAmount));
    setText('live-final-price', formatCurrency(finalPriceToClient));
    setText('live-net-profit', formatCurrency(netProfit));

    // Dynamic Net Profit & Margin Color Indicator
    const netProfitEl = document.getElementById('live-net-profit');
    if (netProfitEl) {
        if (netProfit < 0) {
            netProfitEl.className = 'font-mono font-bold text-sm text-rose-400';
        } else if (effectiveMarginPercent >= 20) {
            netProfitEl.className = 'font-mono font-bold text-sm text-emerald-400';
        } else if (effectiveMarginPercent >= 5) {
            netProfitEl.className = 'font-mono font-bold text-sm text-amber-400';
        } else {
            netProfitEl.className = 'font-mono font-bold text-sm text-slate-300';
        }
    }

    const marginPill = document.querySelector('.profit-margin-pill');
    if (marginPill) {
        marginPill.textContent = `${effectiveMarginPercent >= 0 ? '+' : ''}${effectiveMarginPercent.toFixed(1)}%`;
        if (netProfit < 0) {
            marginPill.className = 'profit-margin-pill px-2 py-0.5 rounded-full text-[10px] font-bold font-mono bg-rose-500/15 text-rose-400 border border-rose-500/30';
        } else if (effectiveMarginPercent >= 20) {
            marginPill.className = 'profit-margin-pill px-2 py-0.5 rounded-full text-[10px] font-bold font-mono bg-emerald-500/15 text-emerald-400 border border-emerald-500/30';
        } else if (effectiveMarginPercent >= 5) {
            marginPill.className = 'profit-margin-pill px-2 py-0.5 rounded-full text-[10px] font-bold font-mono bg-amber-500/15 text-amber-400 border border-amber-500/30';
        } else {
            marginPill.className = 'profit-margin-pill px-2 py-0.5 rounded-full text-[10px] font-bold font-mono bg-slate-800 text-slate-400 border border-slate-700';
        }
    }

    // Dynamic Cost Distribution Mini-Bar
    const barMat = document.querySelector('.cost-bar-mat');
    const barMach = document.querySelector('.cost-bar-mach');
    const barLabor = document.querySelector('.cost-bar-labor');
    const barBom = document.querySelector('.cost-bar-bom');
    const barOver = document.querySelector('.cost-bar-over');
    if (barMat && barMach && barLabor && barBom && barOver) {
        if (baseCost > 0) {
            barMat.style.width = `${((totalMaterialCost / baseCost) * 100).toFixed(1)}%`;
            barMach.style.width = `${((totalMachineCost / baseCost) * 100).toFixed(1)}%`;
            barLabor.style.width = `${((totalLaborCost / baseCost) * 100).toFixed(1)}%`;
            barBom.style.width = `${((totalBOMCost / baseCost) * 100).toFixed(1)}%`;
            barOver.style.width = `${((overheadCost / baseCost) * 100).toFixed(1)}%`;
        } else {
            barMat.style.width = '20%';
            barMach.style.width = '20%';
            barLabor.style.width = '20%';
            barBom.style.width = '20%';
            barOver.style.width = '20%';
        }
    }

    // 6. Production Failure Logs (Scrap Cost) Math
    let totalScrapCost = 0;
    let totalScrapFilamentG = 0;
    let totalScrapTimeHours = 0;
    let totalScrapAbsorbed = 0;

    (state.currentFailures || []).forEach(f => {
        let plate = null;
        if (f.plate_id != null) {
            plate = state.currentPlates.find(p => p.id === f.plate_id);
        } else if (f.plate_idx != null && state.currentPlates[f.plate_idx]) {
            plate = state.currentPlates[f.plate_idx];
        }

        const costInfo = calculateLocalFailureCost(f, plate, printersMap, filamentsMap);
        totalScrapCost += costInfo.total_cost;
        totalScrapFilamentG += (f.lost_filament_weight_g || 0);
        totalScrapTimeHours += (f.lost_time_hours || 0);

        if (!f.charged_to_client) {
            totalScrapAbsorbed += costInfo.total_cost;
        }
    });

    const scrapSection = document.getElementById('live-scrap-section');
    if (scrapSection) {
        if (state.currentFailures && state.currentFailures.length > 0) {
            scrapSection.classList.remove('hidden');
            setText('live-scrap-cost', `- ${formatCurrency(totalScrapCost)}`);
            setText('live-scrap-details', `${totalScrapFilamentG.toFixed(1)}g descartados • ${totalScrapTimeHours.toFixed(1)}h perdidas (${state.currentFailures.length} falha${state.currentFailures.length > 1 ? 's' : ''})`);
            const actualNetProfit = netProfit - totalScrapAbsorbed;
            setText('live-actual-net-profit', formatCurrency(actualNetProfit));
            const actualProfitEl = document.getElementById('live-actual-net-profit');
            if (actualProfitEl) {
                if (actualNetProfit < 0) {
                    actualProfitEl.className = 'font-mono font-bold text-xs text-rose-400';
                } else if (actualNetProfit > 0) {
                    actualProfitEl.className = 'font-mono font-bold text-xs text-emerald-400';
                } else {
                    actualProfitEl.className = 'font-mono font-bold text-xs text-slate-300';
                }
            }
        } else {
            scrapSection.classList.add('hidden');
        }
    }
}

function setText(id, text) {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
}

// ================= SAVING & EXPORTING =================

async function saveCurrentProject(navigateBack = true) {
    normalizeNumericInputs();
    if (state.currentPlates) {
        state.currentPlates.forEach((_, idx) => updatePlateTime(idx));
    }
    const name = document.getElementById('proj-name').value.trim();
    if (!name) {
        showToast('Por favor, informe o título do projeto.', 'error');
        document.getElementById('proj-name').focus();
        return false;
    }

    const payload = {
        name,
        client_name: document.getElementById('proj-client-name').value.trim(),
        client_email: document.getElementById('proj-client-email').value.trim(),
        client_phone: document.getElementById('proj-client-phone').value.trim(),
        status: document.getElementById('proj-status').value,
        cad_hours: parseLocaleFloat(document.getElementById('proj-cad-hours').value, 0),
        cad_hourly_rate: parseLocaleFloat(document.getElementById('proj-cad-rate').value, 0),
        post_process_hours: parseLocaleFloat(document.getElementById('proj-post-hours').value, 0),
        post_process_hourly_rate: parseLocaleFloat(document.getElementById('proj-post-rate').value, 0),
        overhead_cost: parseLocaleFloat(document.getElementById('proj-overhead').value, 0),
        profit_margin_percent: parseLocaleFloat(document.getElementById('proj-margin').value, 0),
        tax_rate_percent: parseLocaleFloat(document.getElementById('proj-tax').value, 0),
        discount_percent: parseLocaleFloat(document.getElementById('proj-discount').value, 0),
        shipping_cost: parseLocaleFloat(document.getElementById('proj-shipping').value, 0),
        delivery_days: (() => { const d = parseInt(document.getElementById('proj-delivery-days')?.value, 10); return isNaN(d) ? 3 : d; })(),
        payment_terms: document.getElementById('proj-payment-terms')?.value.trim() || null,
        warranty_terms: document.getElementById('proj-warranty-terms')?.value.trim() || null,
        notes: document.getElementById('proj-notes').value.trim(),
        plates: state.currentPlates.map(p => ({
            id: p.id || null,
            name: p.name,
            printer_id: p.printer_id,
            filament_id: p.filament_id,
            custom_printer_hourly_rate: p.printer_id ? null : (p.custom_printer_hourly_rate != null ? parseLocaleFloat(p.custom_printer_hourly_rate, 2.50) : 2.50),
            custom_filament_cost_per_g: p.filament_id ? null : (p.custom_filament_cost_per_g != null ? parseLocaleFloat(p.custom_filament_cost_per_g, 0.10) : 0.10),
            print_time_hours: parseLocaleFloat(p.print_time_hours, 0),
            part_weight_g: parseLocaleFloat(p.part_weight_g, 0),
            purge_weight_g: parseLocaleFloat(p.purge_weight_g, 0),
            failure_margin_percent: parseLocaleFloat(p.failure_margin_percent, 0),
            quantity: parseInt(p.quantity, 10) || 1,
            parts_per_plate: parseInt(p.parts_per_plate, 10) || 1,
            slicer_filament_profile: p.slicer_filament_profile || null,
            notes: p.notes,
        })),
        bom_items: state.currentBOM.map(b => ({
            id: b.id || null,
            name: b.name,
            category: b.category,
            quantity: Math.max(1, parseInt(b.quantity, 10) || 1),
            unit_cost: Math.max(0, parseLocaleFloat(b.unit_cost, 0)),
            notes: b.notes,
        })),
        failure_logs: (state.currentFailures || []).map((f, idx) => {
            let targetPlateId = f.plate_id;
            let targetPlateIdx = f.plate_idx;
            if (!targetPlateId && targetPlateIdx != null && state.currentPlates[targetPlateIdx]) {
                targetPlateId = state.currentPlates[targetPlateIdx].id || null;
            } else if (targetPlateId) {
                const foundIdx = state.currentPlates.findIndex(p => p.id === targetPlateId);
                if (foundIdx !== -1) targetPlateIdx = foundIdx;
            }
            return {
                id: f.id || null,
                plate_id: targetPlateId,
                plate_idx: targetPlateIdx != null ? targetPlateIdx : null,
                lost_time_hours: parseLocaleFloat(f.lost_time_hours, 0),
                lost_filament_weight_g: parseLocaleFloat(f.lost_filament_weight_g, 0),
                reason: f.reason || 'other',
                reason_notes: f.reason_notes || null,
                reprinted: Boolean(f.reprinted),
                charged_to_client: Boolean(f.charged_to_client),
            };
        }),
    };

    try {
        if (state.currentProject && state.currentProject.id) {
            // Update existing
            const updated = await API.projects.update(state.currentProject.id, payload);
            showToast('Projeto atualizado com sucesso!', 'success');
            state.currentProject = updated;
            if (updated.plates) {
                state.currentPlates = updated.plates;
            }
            if (updated.bom_items) {
                state.currentBOM = updated.bom_items;
            }
            if (updated.failure_logs) {
                state.currentFailures = updated.failure_logs;
            }
        } else {
            // Create new
            const created = await API.projects.create(payload);
            showToast('Projeto criado com sucesso!', 'success');
            state.currentProject = created;
            if (created.plates) {
                state.currentPlates = created.plates;
            }
            if (created.bom_items) {
                state.currentBOM = created.bom_items;
            }
            if (created.failure_logs) {
                state.currentFailures = created.failure_logs;
            }
        }

        await loadAllData();
        if (navigateBack) {
            navigateTo('projects');
        } else if (state.currentProject && state.currentProject.id) {
            if (typeof window !== 'undefined' && window.location && typeof window.location.hash === 'string') {
                const targetHash = `#/project-editor?id=${state.currentProject.id}`;
                if (window.location.hash !== targetHash) {
                    window.location.hash = targetHash;
                }
            }
        }
        return true;
    } catch (err) {
        showToast(err.message, 'error');
        return false;
    }
}

async function exportCurrentPdf(type = 'client') {
    const saved = await saveCurrentProject(false);
    if (!saved || !state.currentProject || !state.currentProject.id) {
        return;
    }
    API.pdf.preview(state.currentProject.id, type);
}

async function duplicateProject(id) {
    try {
        await API.projects.duplicate(id);
        showToast('Projeto duplicado com sucesso!', 'success');
        await loadAllData();
        renderProjectsTable();
    } catch (err) {
        showToast(err.message, 'error');
    }
}

async function deleteProject(id) {
    if (!confirm('Deseja realmente excluir este orçamento?')) return;
    try {
        await API.projects.delete(id);
        showToast('Projeto excluído com sucesso.', 'success');
        await loadAllData();
        renderProjectsTable();
    } catch (err) {
        showToast(err.message, 'error');
    }
}

// ================= FILE IMPORT HANDLERS (HYBRID 3MF / G-CODE) =================

function setupDropzone() {
    const dropzone = document.getElementById('dropzone');
    const fileInput = document.getElementById('file-slicer-input');

    if (!dropzone || !fileInput) return;

    if (dropzone._dropzoneInitialized) return;
    dropzone._dropzoneInitialized = true;

    dropzone.addEventListener('click', (e) => {
        if (e.target !== fileInput) {
            fileInput.click();
        }
    });

    fileInput.addEventListener('click', (e) => {
        e.stopPropagation();
    });

    ['dragenter', 'dragover'].forEach(eventName => {
        dropzone.addEventListener(eventName, (e) => {
            e.preventDefault();
            e.stopPropagation();
            dropzone.classList.add('dragover');
        });
    });

    ['dragleave'].forEach(eventName => {
        dropzone.addEventListener(eventName, (e) => {
            e.preventDefault();
            e.stopPropagation();
            dropzone.classList.remove('dragover');
        });
    });

    dropzone.addEventListener('drop', (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropzone.classList.remove('dragover');
        if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length > 0) {
            handleSlicerFiles(Array.from(e.dataTransfer.files));
        }
    });

    fileInput.addEventListener('change', (e) => {
        if (e.target.files && e.target.files.length > 0) {
            handleSlicerFiles(Array.from(e.target.files));
            // Reset so same file can be re-selected (issue #20)
            e.target.value = '';
        }
    });

    // Window-level drag-and-drop fallback so dropping anywhere in project-editor imports files
    window.addEventListener('dragover', (e) => {
        e.preventDefault();
    });
    window.addEventListener('drop', (e) => {
        e.preventDefault();
        if (state.activeView === 'project-editor' && e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length > 0) {
            if (!dropzone.contains(e.target)) {
                handleSlicerFiles(Array.from(e.dataTransfer.files));
            }
        }
    });
}

async function handleSlicerFile(file) {
    return handleSlicerFiles([file]);
}

async function handleSlicerFiles(files) {
    if (!files || files.length === 0) return;
    const fileList = Array.from(files);

    // Natural sort files by filename so plate_1, plate_2, ... plate_10 are processed in order
    fileList.sort((a, b) => (a.name || '').localeCompare(b.name || '', undefined, { numeric: true, sensitivity: 'base' }));

    if (fileList.length === 1) {
        showToast(`Processando metadados de ${fileList[0].name}...`, 'info');
    } else {
        showToast(`Processando lote de ${fileList.length} arquivos...`, 'info');
    }

    const defaultPrinter = state.printers[0] || null;
    const allExtractedPlates = [];
    let successCount = 0;

    for (let i = 0; i < fileList.length; i++) {
        const file = fileList[i];
        const name = (file.name || '').toLowerCase();
        // Exact filename without extension
        const cleanFileName = (file.name || `Placa ${allExtractedPlates.length + 1}`).replace(/^.*[\\\/]/, '').replace(/\.(?:gcode\.3mf|3mf|gcode)$/i, '').trim();

        try {
            if (name.endsWith('.3mf') || name.endsWith('.gcode.3mf')) {
                const plates = await parse3mfMetadata(file);
                if (plates && plates.length > 0) {
                    // USER REQUIREMENT: Name of each plate MUST be the corresponding filename without extension
                    if (cleanFileName) {
                        if (plates.length === 1) {
                            plates[0].name = cleanFileName;
                        } else {
                            plates.forEach((p, pIdx) => {
                                p.name = `${cleanFileName} - Placa ${pIdx + 1}`;
                            });
                        }
                    }

                    plates.forEach(p => {
                        // Apply default printer
                        if (defaultPrinter) {
                            p.printer_id = defaultPrinter.id;
                            p.custom_printer_hourly_rate = null;
                        } else {
                            p.printer_id = null;
                            p.custom_printer_hourly_rate = 2.50;
                        }

                        // Match filament material & profile
                        const matchedFilament = (typeof findBestMatchingFilament === 'function')
                            ? findBestMatchingFilament(
                                state.filaments,
                                p.name || '',
                                p.slicer_filament_profile || '',
                                p.filament_type || '',
                                p.filament_color_hex || ''
                            )
                            : (state.filaments?.find(f => (f.material || '').toLowerCase() === (p.filament_type || '').toLowerCase()) || null);

                        if (matchedFilament) {
                            p.filament_id = matchedFilament.id;
                            p.custom_filament_cost_per_g = null;
                        } else {
                            p.filament_id = null;
                            p.custom_filament_cost_per_g = 0.10;
                        }

                        p.nozzle_diameter = p.nozzle_diameter || '0.4';
                        p.bed_type = p.bed_type || 'Textured PEI';
                        p.layer_height = p.layer_height || '0.20';
                        p.failure_margin_percent = (state.user?.default_failure_rate ?? 10);
                        p.quantity = p.quantity || 1;
                        p.notes = p.notes || '';
                    });

                    allExtractedPlates.push(...plates);
                    successCount++;
                }
            } else if (name.endsWith('.gcode')) {
                const text = await file.text();
                const meta = parseGcodeMetadata(text);
                const newPlate = {
                    name: cleanFileName || `Placa ${allExtractedPlates.length + 1}`,
                    printer_id: defaultPrinter ? defaultPrinter.id : null,
                    filament_id: null,
                    custom_printer_hourly_rate: defaultPrinter ? null : 2.50,
                    custom_filament_cost_per_g: null,
                    nozzle_diameter: '0.4',
                    bed_type: 'Textured PEI',
                    layer_height: '0.20',
                    print_time_hours: meta.print_time_hours || 0,
                    part_weight_g: meta.part_weight_g || 0,
                    purge_weight_g: 0,
                    slicer_filament_profile: cleanFilamentProfileName(meta.slicer_filament_profile, file.name) || null,
                    failure_margin_percent: (state.user?.default_failure_rate ?? 10),
                    quantity: 1,
                    notes: '',
                };

                const matchedFilament = (typeof findBestMatchingFilament === 'function')
                    ? findBestMatchingFilament(
                        state.filaments,
                        newPlate.name || '',
                        meta.slicer_filament_profile || '',
                        meta.filament_type || '',
                        meta.filament_color_hex || ''
                    )
                    : (state.filaments?.find(f => (f.material || '').toLowerCase() === (meta.filament_type || '').toLowerCase()) || null);

                if (matchedFilament) {
                    newPlate.filament_id = matchedFilament.id;
                    newPlate.custom_filament_cost_per_g = null;
                } else {
                    newPlate.filament_id = null;
                    newPlate.custom_filament_cost_per_g = 0.10;
                }

                allExtractedPlates.push(newPlate);
                successCount++;

                // Pre-calculate layer analysis in background (in-memory only, engatilhado for failure assistant)
                const capturedPlate = newPlate;
                analyzeFailureFile(file, 1, capturedPlate.part_weight_g, capturedPlate.print_time_hours)
                    .then(analysis => {
                        capturedPlate._layersAnalysis = analysis;
                        capturedPlate._layersFileName = file.name;
                    })
                    .catch(() => {});
            } else {
                showToast(`Formato não suportado para "${file.name || 'arquivo'}". Utilize arquivos .3mf, .gcode ou .gcode.3mf.`, 'error');
            }
        } catch (err) {
            showToast(`Erro ao ler "${file.name || 'arquivo'}": ${err.message}`, 'error');
        }
    }

    if (allExtractedPlates.length > 0) {
        // If only 1 empty plate exists, replace it, else append
        if (state.currentPlates.length === 1 && state.currentPlates[0].print_time_hours === 0 && state.currentPlates[0].part_weight_g === 0) {
            state.currentPlates = allExtractedPlates;
        } else {
            state.currentPlates = [...state.currentPlates, ...allExtractedPlates];
        }

        if (fileList.length === 1) {
            const firstName = (fileList[0].name || '').toLowerCase();
            const fileTypeLabel = firstName.endsWith('.gcode.3mf') ? '.gcode.3mf' : firstName.endsWith('.gcode') ? 'G-Code' : '3MF';
            showToast(`Arquivo ${fileTypeLabel} lido! ${allExtractedPlates.length} placa(s) adicionada(s).`, 'success');
        } else {
            showToast(`Lote concluído: ${successCount} arquivo(s) processado(s)! ${allExtractedPlates.length} placa(s) adicionada(s).`, 'success');
        }

        renderPlates();
        recalcLiveSummary();
    }
}

async function handleSinglePlateFile(e, plateIdx) {
    const file = e.target.files[0];
    // Reset input value so re-selecting the same file triggers 'change' again (issue #20)
    if (e.target) e.target.value = '';
    if (!file) return;

    try {
        const name = file.name.toLowerCase();
        const cleanName = (file.name || '').replace(/\.(?:gcode\.3mf|3mf|gcode)$/i, '').trim();
        if (name.endsWith('.3mf') || name.endsWith('.gcode.3mf')) {
            const plates = await parse3mfMetadata(file);
            if (plates.length > 0) {
                if (cleanName) {
                    state.currentPlates[plateIdx].name = cleanName;
                }
                state.currentPlates[plateIdx].print_time_hours = plates[0].print_time_hours;
                state.currentPlates[plateIdx].part_weight_g = plates[0].part_weight_g;
                state.currentPlates[plateIdx].purge_weight_g = plates[0].purge_weight_g;
                state.currentPlates[plateIdx].slicer_filament_profile = cleanFilamentProfileName(plates[0].slicer_filament_profile, file.name) || null;

                const matchedFilament = (typeof findBestMatchingFilament === 'function')
                    ? findBestMatchingFilament(
                        state.filaments,
                        state.currentPlates[plateIdx].name || '',
                        plates[0].slicer_filament_profile || '',
                        plates[0].filament_type || '',
                        plates[0].filament_color_hex || ''
                    )
                    : (state.filaments?.find(f => (f.material || '').toLowerCase() === (plates[0].filament_type || '').toLowerCase()) || null);
                if (matchedFilament) {
                    state.currentPlates[plateIdx].filament_id = matchedFilament.id;
                    state.currentPlates[plateIdx].custom_filament_cost_per_g = null;
                }

                const fileTypeLabel = name.endsWith('.gcode.3mf') ? '.gcode.3mf' : '3MF';
                showToast(`Placa atualizada com dados do ${fileTypeLabel}!`, 'success');

                // Pre-calculate layer analysis in background (in-memory only, engatilhado for failure assistant)
                analyzeFailureFile(file, plateIdx + 1, state.currentPlates[plateIdx].part_weight_g, state.currentPlates[plateIdx].print_time_hours)
                    .then(analysis => {
                        if (state.currentPlates[plateIdx]) {
                            state.currentPlates[plateIdx]._layersAnalysis = analysis;
                            state.currentPlates[plateIdx]._layersFileName = file.name;
                        }
                    })
                    .catch(() => {});
            }
        } else if (name.endsWith('.gcode')) {
            const text = await file.text();
            const meta = parseGcodeMetadata(text, file.name);
            if (cleanName) {
                state.currentPlates[plateIdx].name = cleanName;
            }
            state.currentPlates[plateIdx].print_time_hours = meta.print_time_hours;
            state.currentPlates[plateIdx].part_weight_g = meta.part_weight_g;
            state.currentPlates[plateIdx].slicer_filament_profile = cleanFilamentProfileName(meta.slicer_filament_profile, file.name) || null;

            const matchedFilament = (typeof findBestMatchingFilament === 'function')
                ? findBestMatchingFilament(
                    state.filaments,
                    state.currentPlates[plateIdx].name || '',
                    meta.slicer_filament_profile || '',
                    meta.filament_type || '',
                    meta.filament_color_hex || ''
                )
                : (state.filaments?.find(f => (f.material || '').toLowerCase() === (meta.filament_type || '').toLowerCase()) || null);
                if (matchedFilament) {
                    state.currentPlates[plateIdx].filament_id = matchedFilament.id;
                    state.currentPlates[plateIdx].custom_filament_cost_per_g = null;
                }

            showToast(`Placa atualizada com dados do G-Code!`, 'success');

            // Pre-calculate layer analysis in background (in-memory only, engatilhado for failure assistant)
            analyzeFailureFile(file, plateIdx + 1, state.currentPlates[plateIdx].part_weight_g, state.currentPlates[plateIdx].print_time_hours)
                .then(analysis => {
                    if (state.currentPlates[plateIdx]) {
                        state.currentPlates[plateIdx]._layersAnalysis = analysis;
                        state.currentPlates[plateIdx]._layersFileName = file.name;
                    }
                })
                .catch(() => {});
        } else {
            showToast('Formato não suportado. Utilize arquivos .3mf, .gcode ou .gcode.3mf.', 'error');
            return;
        }
        renderPlates();
        recalcLiveSummary();
    } catch (err) {
        showToast(`Erro ao carregar arquivo: ${err.message}`, 'error');
    }
}

function editPrinter(id) {
    const printer = state.printers.find(p => p.id === id);
    if (printer) openPrinterModal(printer);
}

function openPrinterModal(printer = null) {
    const modal = document.getElementById('modal-printer');
    const title = document.getElementById('modal-printer-title');
    modal.classList.remove('hidden');

    if (printer) {
        title.innerHTML = `<i data-lucide="printer" class="w-5 h-5 text-blue-400"></i> Editar Impressora`;
        document.getElementById('printer-id').value = printer.id;
        document.getElementById('printer-name').value = printer.name;
        document.getElementById('printer-model').value = printer.model || '';
        document.getElementById('printer-cost').value = printer.acquisition_cost;
        document.getElementById('printer-lifespan').value = printer.lifespan_hours;
        document.getElementById('printer-power').value = printer.avg_power_watts;
        document.getElementById('printer-maintenance').value = printer.maintenance_cost_per_hour;
        document.getElementById('printer-energy').value = printer.energy_rate_kwh;
    } else {
        title.innerHTML = `<i data-lucide="printer" class="w-5 h-5 text-blue-400"></i> Cadastrar Impressora`;
        document.getElementById('printer-id').value = '';
        document.getElementById('printer-name').value = '';
        document.getElementById('printer-model').value = '';
        document.getElementById('printer-cost').value = '3500';
        document.getElementById('printer-lifespan').value = '5000';
        document.getElementById('printer-power').value = '150';
        document.getElementById('printer-maintenance').value = '1.0';
        document.getElementById('printer-energy').value = (state.user?.default_energy_rate ?? 0.85);
    }
    refreshIcons();
}

function closePrinterModal() {
    document.getElementById('modal-printer').classList.add('hidden');
}

async function handleSavePrinter(e) {
    e.preventDefault();
    normalizeNumericInputs();
    const id = document.getElementById('printer-id').value;
    const payload = {
        name: document.getElementById('printer-name').value.trim(),
        model: document.getElementById('printer-model').value.trim(),
        acquisition_cost: parseLocaleFloat(document.getElementById('printer-cost').value, 0),
        lifespan_hours: parseLocaleFloat(document.getElementById('printer-lifespan').value, 5000),
        avg_power_watts: parseLocaleFloat(document.getElementById('printer-power').value, 150),
        maintenance_cost_per_hour: parseLocaleFloat(document.getElementById('printer-maintenance').value, 1.0),
        energy_rate_kwh: parseLocaleFloat(document.getElementById('printer-energy').value, 0.85),
    };

    try {
        if (id) {
            await API.printers.update(id, payload);
            showToast('Impressora atualizada com sucesso!', 'success');
        } else {
            await API.printers.create(payload);
            showToast('Impressora cadastrada com sucesso!', 'success');
        }
        closePrinterModal();
        await loadAllData();
        renderPrintersGrid();
    } catch (err) {
        showToast(err.message, 'error');
    }
}

async function deletePrinter(id) {
    if (!confirm('Deseja realmente remover esta impressora?')) return;
    try {
        await API.printers.delete(id);
        showToast('Impressora removida.', 'success');
        await loadAllData();
        renderPrintersGrid();
    } catch (err) {
        showToast(err.message, 'error');
    }
}

// Issue #22 & #25: Real-time search/filter for printers grid (search term + operational status)
function clearPrinterFilters() {
    const inp = document.getElementById('printer-search-input');
    if (inp) inp.value = '';
    const st = document.getElementById('printer-status-filter');
    if (st) st.value = 'all';
    filterPrinters();
}
window.clearPrinterFilters = clearPrinterFilters;

function filterPrinters() {
    const term = (document.getElementById('printer-search-input')?.value || '').trim();
    const status = (document.getElementById('printer-status-filter')?.value || 'all').trim();
    renderPrintersGrid(term, status);
}
window.filterPrinters = filterPrinters;

function renderPrintersGrid(filterTerm = null, filterStatus = null) {
    const grid = document.getElementById('printers-grid');
    if (!grid) return;

    const term = (filterTerm !== null && filterTerm !== undefined ? filterTerm : (document.getElementById('printer-search-input')?.value || '')).trim();
    const status = (filterStatus !== null && filterStatus !== undefined ? filterStatus : (document.getElementById('printer-status-filter')?.value || 'all')).trim();

    let printers = state.printers;
    if (status === 'active') {
        printers = printers.filter(p => p.is_active !== false);
    } else if (status === 'inactive') {
        printers = printers.filter(p => p.is_active === false);
    }
    if (term) {
        printers = printers.filter(p =>
            matchesSearch(`${p.name || ''} ${p.model || ''}`, term)
        );
    }

    if (state.printers.length === 0) {
        grid.innerHTML = `
            <div class="col-span-full card-dark p-12 text-center text-slate-400">
                <i data-lucide="printer" class="w-12 h-12 mx-auto mb-3 text-slate-600"></i>
                <h4 class="text-base font-bold text-white">Nenhuma impressora cadastrada</h4>
                <p class="text-xs text-slate-400 mt-1 max-w-md mx-auto">Cadastre suas impressoras reais para calcular depreciação por hora de uso, custo em kWh de energia elétrica e manutenção preventiva.</p>
                <button onclick="openPrinterModal()" class="mt-4 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold">
                    + Cadastrar Impressora
                </button>
            </div>
        `;
        refreshIcons();
        return;
    }

    if (printers.length === 0 && (term || status !== 'all')) {
        const statusLabel = status === 'active' ? 'ativas' : (status === 'inactive' ? 'inativas/manutenção' : '');
        const filterDesc = [
            term ? `busca "<strong class="text-white">${term}</strong>"` : '',
            statusLabel ? `status "<strong class="text-white">${statusLabel}</strong>"` : ''
        ].filter(Boolean).join(' e ');

        grid.innerHTML = `
            <div class="col-span-full card-dark p-8 text-center text-slate-400">
                <i data-lucide="search-x" class="w-10 h-10 mx-auto mb-3 text-slate-600"></i>
                <p class="text-sm">Nenhuma impressora encontrada para os filtros aplicados (${filterDesc}).</p>
                <button type="button" onclick="clearPrinterFilters()" class="mt-3 inline-block px-3 py-1 bg-slate-800 hover:bg-slate-700 text-blue-400 rounded text-xs font-medium transition-colors">
                    Limpar filtros
                </button>
            </div>
        `;
        refreshIcons();
        return;
    }

    grid.innerHTML = printers.map(p => {
        const rates = p.rates_breakdown || {};
        return `
            <div class="card-dark p-6 space-y-4 hover:border-slate-600 transition-all flex flex-col justify-between">
                <div>
                    <div class="flex items-start justify-between">
                        <div>
                            <h4 class="font-bold text-white text-base">${p.name}</h4>
                            <p class="text-xs text-slate-400">${p.model || 'FDM'}</p>
                        </div>
                        <div class="flex items-center gap-1">
                            <button onclick="editPrinter(${p.id})" class="p-1 text-slate-400 hover:text-white transition-colors" title="Editar">
                                <i data-lucide="edit-2" class="w-4 h-4"></i>
                            </button>
                            <button onclick="deletePrinter(${p.id})" class="p-1 text-slate-400 hover:text-red-400 transition-colors" title="Excluir">
                                <i data-lucide="trash-2" class="w-4 h-4"></i>
                            </button>
                        </div>
                    </div>

                    <!-- Highlighted Machine Rate -->
                    <div class="mt-4 p-3 rounded-lg bg-blue-950/30 border border-blue-800/40 text-center">
                        <span class="text-[10px] uppercase font-semibold text-blue-300 tracking-wider">Tarifa Horária Total</span>
                        <div class="text-2xl font-black text-blue-400 mt-0.5">
                            ${formatCurrency(p.machine_hourly_rate)}<span class="text-xs font-normal text-slate-400">/h</span>
                        </div>
                    </div>

                    <!-- Breakdown Table -->
                    <div class="mt-4 space-y-2 text-xs text-slate-300">
                        <div class="flex justify-between">
                            <span class="text-slate-400">Depreciação:</span>
                            <span>${formatCurrency(rates.depreciation_per_hour || 0)}/h</span>
                        </div>
                        <div class="flex justify-between">
                            <span class="text-slate-400">Energia (${p.avg_power_watts}W):</span>
                            <span>${formatCurrency(rates.energy_cost_per_hour || 0)}/h</span>
                        </div>
                        <div class="flex justify-between">
                            <span class="text-slate-400">Reserva Manutenção:</span>
                            <span>${formatCurrency(rates.maintenance_cost_per_hour || 0)}/h</span>
                        </div>
                    </div>
                </div>

                <div class="pt-3 border-t border-slate-800 text-[11px] text-slate-400 flex justify-between">
                    <span>Vida útil: ${p.lifespan_hours} h</span>
                    <span>Aquisição: ${formatCurrency(p.acquisition_cost)}</span>
                </div>
            </div>
        `;
    }).join('');
    refreshIcons();
}


function editFilament(id) {
    const filament = state.filaments.find(f => f.id === id || String(f.id) === String(id));
    if (filament) openFilamentModal(filament);
}

function duplicateFilament(id) {
    const filament = state.filaments.find(f => f.id === id || String(f.id) === String(id));
    if (filament) openFilamentModal(filament, true);
}

// Standard reference densities in g/cm³ for 3D printing polymers
const MATERIAL_DENSITIES = {
    'PLA': 1.24,
    'PETG': 1.27,
    'ABS': 1.04,
    'TPU': 1.21,
    'ASA': 1.07,
    'Resina': 1.15,
    'Outro': 1.24,
};

// Issue #24 & #26: Handle material dropdown change with preview update and suggested density
function onFilamentMaterialChange() {
    const mat = document.getElementById('filament-material')?.value || 'PLA';
    const densityInput = document.getElementById('filament-density');
    if (densityInput) {
        densityInput.value = MATERIAL_DENSITIES[mat] !== undefined ? MATERIAL_DENSITIES[mat] : 1.24;
    }
    updateFilamentNamePreview();
}
window.onFilamentMaterialChange = onFilamentMaterialChange;

function updateFilamentNamePreview() {
    const mat = document.getElementById('filament-material')?.value.trim() || 'PLA';
    const colInput = document.getElementById('filament-color');
    const colVal = colInput?.value.trim();
    const col = colVal || (colInput?.placeholder && colInput.placeholder.includes('nova cor') ? 'Nova Cor' : 'Preto');
    const brd = document.getElementById('filament-brand')?.value.trim() || 'Marca';
    const hex = document.getElementById('filament-color-hex')?.value || '#10b981';
    const textElem = document.getElementById('filament-preview-text');
    const dotElem = document.getElementById('filament-preview-dot');
    if (textElem) textElem.innerText = `${mat} ${col} - ${brd}`;
    if (dotElem) dotElem.style.backgroundColor = hex;
}

function openFilamentModal(filament = null, isDuplicate = false) {
    const modal = document.getElementById('modal-filament');
    const title = document.getElementById('modal-filament-title');
    const colorInput = document.getElementById('filament-color');
    modal.classList.remove('hidden');

    if (filament && !isDuplicate) {
        title.textContent = 'Editar Filamento';
        document.getElementById('filament-id').value = filament.id;
        document.getElementById('filament-material').value = filament.material || 'PLA';
        document.getElementById('filament-brand').value = filament.brand || '';
        document.getElementById('filament-color').value = filament.color || '';
        document.getElementById('filament-color-hex').value = filament.color_hex || '#10b981';
        document.getElementById('filament-density').value = filament.density_g_cm3 != null ? filament.density_g_cm3 : (MATERIAL_DENSITIES[filament.material] || 1.24);
        document.getElementById('filament-weight').value = filament.spool_weight_g;
        document.getElementById('filament-price').value = filament.spool_price;
        if (colorInput) colorInput.placeholder = 'Ex: Preto';
    } else if (filament && isDuplicate) {
        title.textContent = 'Cadastrar Filamento (Duplicar)';
        document.getElementById('filament-id').value = '';
        document.getElementById('filament-material').value = filament.material || 'PLA';
        document.getElementById('filament-brand').value = filament.brand || '';
        document.getElementById('filament-color').value = '';
        document.getElementById('filament-color-hex').value = filament.color_hex || '#10b981';
        document.getElementById('filament-density').value = filament.density_g_cm3 != null ? filament.density_g_cm3 : (MATERIAL_DENSITIES[filament.material] || 1.24);
        document.getElementById('filament-weight').value = filament.spool_weight_g;
        document.getElementById('filament-price').value = filament.spool_price;
        if (colorInput) {
            colorInput.placeholder = 'Digite a nova cor...';
            try {
                colorInput.focus();
                colorInput.select();
            } catch (_) {}
            setTimeout(() => {
                try {
                    colorInput.focus();
                    colorInput.select();
                } catch (_) {}
            }, 50);
        }
    } else {
        title.textContent = 'Cadastrar Filamento';
        document.getElementById('filament-id').value = '';
        document.getElementById('filament-material').value = 'PLA';
        document.getElementById('filament-brand').value = '';
        document.getElementById('filament-color').value = '';
        document.getElementById('filament-color-hex').value = '#10b981';
        document.getElementById('filament-density').value = '1.24';
        document.getElementById('filament-weight').value = '1000';
        document.getElementById('filament-price').value = '95.00';
        if (colorInput) colorInput.placeholder = 'Ex: Preto';
    }
    updateFilamentNamePreview();
    refreshIcons();
}

function closeFilamentModal() {
    document.getElementById('modal-filament').classList.add('hidden');
    document.getElementById('filament-id').value = '';
    const colorInput = document.getElementById('filament-color');
    if (colorInput) colorInput.placeholder = 'Ex: Preto';
}

async function handleSaveFilament(e) {
    e.preventDefault();
    normalizeNumericInputs();
    const id = document.getElementById('filament-id').value;
    const mat = document.getElementById('filament-material').value;
    const brand = document.getElementById('filament-brand').value.trim();
    if (!brand) {
        showToast('Informe a marca do filamento.', 'error');
        document.getElementById('filament-brand')?.focus();
        return;
    }
    const color = document.getElementById('filament-color').value.trim();
    if (!color) {
        showToast('Informe a cor do filamento.', 'error');
        document.getElementById('filament-color')?.focus();
        return;
    }
    const colorHex = document.getElementById('filament-color-hex').value || '#10b981';
    const standardName = `${mat} ${color} - ${brand}`;

    const payload = {
        name: standardName,
        brand: brand,
        material: mat,
        color: color,
        color_hex: colorHex,
        density_g_cm3: parseLocaleFloat(document.getElementById('filament-density')?.value, 1.24),
        spool_weight_g: parseLocaleFloat(document.getElementById('filament-weight').value, 1000),
        spool_price: parseLocaleFloat(document.getElementById('filament-price').value, 90),
    };

    try {
        if (id) {
            await API.filaments.update(id, payload);
            showToast('Filamento atualizado com sucesso!', 'success');
        } else {
            await API.filaments.create(payload);
            showToast('Filamento cadastrado com sucesso!', 'success');
        }
        closeFilamentModal();
        await loadAllData();
        renderFilamentsGrid();
    } catch (err) {
        showToast(err.message, 'error');
    }
}

async function deleteFilament(id) {
    if (!confirm('Deseja realmente remover este filamento?')) return;
    try {
        await API.filaments.delete(id);
        showToast('Filamento removido.', 'success');
        await loadAllData();
        renderFilamentsGrid();
    } catch (err) {
        showToast(err.message, 'error');
    }
}

// Issue #22 & #25: Real-time search/filter for filaments grid (search term + material filter)
function clearFilamentFilters() {
    const inp = document.getElementById('filament-search-input');
    if (inp) inp.value = '';
    const mat = document.getElementById('filament-material-filter');
    if (mat) mat.value = '';
    filterFilaments();
}
window.clearFilamentFilters = clearFilamentFilters;

function filterFilaments() {
    const term = (document.getElementById('filament-search-input')?.value || '').trim();
    const material = (document.getElementById('filament-material-filter')?.value || '').trim();
    renderFilamentsGrid(term, material);
}
window.filterFilaments = filterFilaments;

function renderFilamentsGrid(filterTerm = null, filterMaterial = null) {
    const grid = document.getElementById('filaments-grid');
    if (!grid) return;

    const term = (filterTerm !== null && filterTerm !== undefined ? filterTerm : (document.getElementById('filament-search-input')?.value || '')).trim();
    const material = (filterMaterial !== null && filterMaterial !== undefined ? filterMaterial : (document.getElementById('filament-material-filter')?.value || '')).trim();

    let filaments = state.filaments;
    if (material) {
        filaments = filaments.filter(f => (f.material || '').toUpperCase() === material.toUpperCase());
    }
    if (term) {
        filaments = filaments.filter(f =>
            matchesSearch(`${f.name || ''} ${f.brand || ''} ${f.material || ''} ${f.color || ''}`, term)
        );
    }

    if (state.filaments.length === 0) {
        grid.innerHTML = `
            <div class="col-span-full card-dark p-12 text-center text-slate-400">
                <i data-lucide="cylinder" class="w-12 h-12 mx-auto mb-3 text-slate-600"></i>
                <h4 class="text-base font-bold text-white">Nenhum filamento cadastrado</h4>
                <p class="text-xs text-slate-400 mt-1 max-w-md mx-auto">Cadastre suas marcas e carretéis reais para apurar o custo exato em gramas de cada projeto impresso.</p>
                <button onclick="openFilamentModal()" class="mt-4 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold">
                    + Cadastrar Filamento
                </button>
            </div>
        `;
        refreshIcons();
        return;
    }

    if (filaments.length === 0 && (term || material)) {
        const filterDesc = [
            term ? `busca "<strong class="text-white">${term}</strong>"` : '',
            material ? `material "<strong class="text-white">${material}</strong>"` : ''
        ].filter(Boolean).join(' e ');

        grid.innerHTML = `
            <div class="col-span-full card-dark p-8 text-center text-slate-400">
                <i data-lucide="search-x" class="w-10 h-10 mx-auto mb-3 text-slate-600"></i>
                <p class="text-sm">Nenhum filamento encontrado para os filtros aplicados (${filterDesc}).</p>
                <button type="button" onclick="clearFilamentFilters()" class="mt-3 inline-block px-3 py-1 bg-slate-800 hover:bg-slate-700 text-blue-400 rounded text-xs font-medium transition-colors">
                    Limpar filtros
                </button>
            </div>
        `;
        refreshIcons();
        return;
    }

    grid.innerHTML = filaments.map(f => {
        const matLower = (f.material || 'other').toLowerCase();
        return `
            <div class="card-dark p-6 space-y-4 hover:border-slate-600 transition-all flex flex-col justify-between">
                <div>
                    <div class="flex items-start justify-between gap-2">
                        <div class="flex items-center gap-3 min-w-0 flex-1">
                            <div class="w-10 h-10 rounded-xl border border-slate-700/60 flex items-center justify-center relative shadow-sm shrink-0" style="background-color: ${f.color_hex || '#10b981'}22;">
                                <span class="w-4 h-4 rounded-full border border-white/30 shadow-sm" style="background-color: ${f.color_hex || '#10b981'};"></span>
                            </div>
                            <div class="min-w-0 flex-1">
                                <h4 class="font-bold text-white text-sm truncate" title="${f.name}">${f.name}</h4>
                                <p class="text-xs text-slate-400 mt-1 flex items-center gap-1.5 truncate">
                                    <span class="inline-block w-2.5 h-2.5 rounded-full border border-white/20 shadow-sm shrink-0" style="background-color: ${f.color_hex || '#10b981'};"></span>
                                    <span class="truncate">${f.brand || 'Genérico'} • ${f.color || 'Cor padrão'}</span>
                                </p>
                            </div>
                        </div>
                        <div class="flex items-center gap-1 shrink-0">
                            <button onclick="duplicateFilament(${f.id})" class="p-1 text-slate-400 hover:text-blue-400 transition-colors" title="Duplicar">
                                <i data-lucide="copy" class="w-4 h-4"></i>
                            </button>
                            <button onclick="editFilament(${f.id})" class="p-1 text-slate-400 hover:text-white transition-colors" title="Editar">
                                <i data-lucide="edit-2" class="w-4 h-4"></i>
                            </button>
                            <button onclick="deleteFilament(${f.id})" class="p-1 text-slate-400 hover:text-red-400 transition-colors" title="Excluir">
                                <i data-lucide="trash-2" class="w-4 h-4"></i>
                            </button>
                        </div>
                    </div>

                    <!-- Highlighted Gram Cost -->
                    <div class="mt-4 p-3 rounded-lg bg-emerald-950/30 border border-emerald-800/40 text-center">
                        <span class="text-[10px] uppercase font-semibold text-emerald-300 tracking-wider">Custo por Grama</span>
                        <div class="text-2xl font-black text-emerald-400 mt-0.5">
                            R$ ${f.cost_per_gram.toFixed(2)}<span class="text-xs font-normal text-slate-400">/g</span>
                        </div>
                    </div>
                </div>

                <div class="pt-3 border-t border-slate-800 text-[11px] text-slate-400 flex justify-between">
                    <span>Carretel: ${f.spool_weight_g} g</span>
                    <span>Preço: ${formatCurrency(f.spool_price)}</span>
                </div>
            </div>
        `;
    }).join('');
    refreshIcons();
}


// ================= SETTINGS & PREFERENCES =================

function populateSettingsForm() {
    const u = state.user;
    if (!u) return;

    document.getElementById('pref-company').value = u.company_name || '';
    document.getElementById('pref-fullname').value = u.full_name || '';
    document.getElementById('pref-phone').value = u.phone ? formatPhoneInput(u.phone) : '';
    document.getElementById('pref-pix').value = u.pix_key || '';
    document.getElementById('pref-energy').value = u.default_energy_rate ?? 0.85;
    document.getElementById('pref-margin').value = u.default_profit_margin ?? 30;
    document.getElementById('pref-tax').value = u.default_tax_rate ?? 6;
    document.getElementById('pref-failure').value = u.default_failure_rate ?? 10;
    document.getElementById('pref-cad-rate').value = u.default_cad_rate ?? 50;
    document.getElementById('pref-post-rate').value = u.default_post_rate ?? 30;
    document.getElementById('pref-payment-terms').value = u.default_payment_terms || '';
    document.getElementById('pref-warranty-terms').value = u.default_warranty_terms || '';
    const elItemPrices = document.getElementById('pref-pdf-show-item-prices');
    if (elItemPrices) elItemPrices.checked = Boolean(u.pdf_show_item_prices);
    const elShowMat = document.getElementById('pref-pdf-show-material');
    if (elShowMat) elShowMat.checked = Boolean(u.pdf_show_material);
    const elShowTime = document.getElementById('pref-pdf-show-print-time');
    if (elShowTime) elShowTime.checked = Boolean(u.pdf_show_print_time);
    const elBom = document.getElementById('pref-pdf-bom-display');
    if (elBom) elBom.value = u.pdf_bom_display || 'hidden';
    const elLabor = document.getElementById('pref-pdf-labor-display');
    if (elLabor) elLabor.value = u.pdf_labor_display || 'hidden';
}

async function handleSavePreferences(e) {
    e.preventDefault();
    normalizeNumericInputs();
    const payload = {
        company_name: document.getElementById('pref-company').value.trim(),
        full_name: document.getElementById('pref-fullname').value.trim(),
        phone: document.getElementById('pref-phone').value.trim(),
        pix_key: document.getElementById('pref-pix').value.trim(),
        default_energy_rate: parseLocaleFloat(document.getElementById('pref-energy').value, 0.85),
        default_profit_margin: parseLocaleFloat(document.getElementById('pref-margin').value, 30),
        default_tax_rate: parseLocaleFloat(document.getElementById('pref-tax').value, 6),
        default_failure_rate: parseLocaleFloat(document.getElementById('pref-failure').value, 10),
        default_cad_rate: parseLocaleFloat(document.getElementById('pref-cad-rate').value, 50),
        default_post_rate: parseLocaleFloat(document.getElementById('pref-post-rate').value, 30),
        default_payment_terms: document.getElementById('pref-payment-terms')?.value.trim() || null,
        default_warranty_terms: document.getElementById('pref-warranty-terms')?.value.trim() || null,
        pdf_show_item_prices: Boolean(document.getElementById('pref-pdf-show-item-prices')?.checked),
        pdf_show_material: Boolean(document.getElementById('pref-pdf-show-material')?.checked),
        pdf_show_print_time: Boolean(document.getElementById('pref-pdf-show-print-time')?.checked),
        pdf_bom_display: document.getElementById('pref-pdf-bom-display')?.value || 'hidden',
        pdf_labor_display: document.getElementById('pref-pdf-labor-display')?.value || 'hidden',
    };

    try {
        const updated = await API.auth.updatePreferences(payload);
        state.user = updated;
        updateUserUI();
        showToast('Preferências salvas com sucesso!', 'success');
    } catch (err) {
        showToast(err.message, 'error');
    }
}

// ================= SUMMARY PANEL STICKY HEIGHT ADAPTATION =================

function updateSummaryPanelHeight() {
    if (typeof window === 'undefined' || typeof document === 'undefined') return;
    if (typeof document.querySelector !== 'function') return;
    const card = document.querySelector('.summary-panel-card');
    if (!card) return;
    if (typeof window.innerWidth === 'number' && window.innerWidth < 1024) {
        card.style.height = '';
        card.style.maxHeight = '';
        return;
    }
    const col = card.parentElement;
    if (!col || typeof col.getBoundingClientRect !== 'function') return;
    const colRect = col.getBoundingClientRect();
    const stickyTop = 80; // 5rem = 80px (offset below header)
    const currentTop = Math.max(colRect.top, stickyTop);
    const bottomMargin = 20; // 20px padding from screen bottom
    const availableHeight = Math.floor((window.innerHeight || 800) - currentTop - bottomMargin);
    if (availableHeight > 320) {
        card.style.height = `${availableHeight}px`;
        card.style.maxHeight = `${availableHeight}px`;
    }
}

function setupSummaryPanelStickyHeight() {
    if (typeof window === 'undefined' || typeof document === 'undefined') return;
    const main = typeof document.querySelector === 'function' ? document.querySelector('main') : null;
    if (main && typeof main.addEventListener === 'function') {
        main.addEventListener('scroll', updateSummaryPanelHeight, { passive: true });
    }
    if (typeof window.addEventListener === 'function') {
        window.addEventListener('resize', updateSummaryPanelHeight);
    }
    updateSummaryPanelHeight();
    initSmoothScroll();
}

// ================= SMOOTH SCROLL ENGINE =================

function initSmoothScroll() {
    if (typeof window === 'undefined' || typeof document === 'undefined') return;

    function attachSmoothScroll(element) {
        if (!element || element._hasSmoothScroll || typeof element.addEventListener !== 'function') return;
        element._hasSmoothScroll = true;

        let targetY = element.scrollTop || 0;
        let currentY = element.scrollTop || 0;
        let isRunning = false;

        function step() {
            const diff = targetY - currentY;
            if (Math.abs(diff) < 0.75) {
                currentY = targetY;
                element.scrollTop = Math.round(currentY);
                isRunning = false;
                return;
            }

            // Snappy and natural momentum easing (0.15)
            currentY += diff * 0.15;
            element.scrollTop = Math.round(currentY);
            if (typeof requestAnimationFrame !== 'undefined') {
                requestAnimationFrame(step);
            } else {
                isRunning = false;
            }
        }

        element.addEventListener('wheel', (e) => {
            // Ignore horizontal wheel, zoom gestures (ctrl/meta), or shift modifier
            if (e.ctrlKey || e.metaKey || e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;

            // Do not hijack scroll if user is scrolling over a filament dropdown menu
            if (e.target && typeof e.target.closest === 'function' && e.target.closest('.filament-dropdown-menu')) return;

            // Sync position if user scrolled via scrollbar thumb or keyboard
            if (!isRunning) {
                currentY = element.scrollTop;
                targetY = element.scrollTop;
            }

            // Normalize line vs pixel delta
            let delta = e.deltaY;
            if (e.deltaMode === 1) delta *= 33; // Line delta
            else if (e.deltaMode === 2) delta *= (element.clientHeight || 500); // Page delta

            const maxScroll = (element.scrollHeight || 0) - (element.clientHeight || 0);
            if (maxScroll <= 0) return;

            // Clamped target
            const nextTarget = Math.max(0, Math.min(maxScroll, targetY + delta));
            if (nextTarget === targetY) return;

            targetY = nextTarget;
            if (typeof e.preventDefault === 'function') {
                e.preventDefault();
            }

            if (!isRunning) {
                isRunning = true;
                if (typeof requestAnimationFrame !== 'undefined') {
                    requestAnimationFrame(step);
                } else {
                    element.scrollTop = targetY;
                    isRunning = false;
                }
            }
        }, { passive: false });

        element.addEventListener('scroll', () => {
            if (!isRunning) {
                currentY = element.scrollTop;
                targetY = element.scrollTop;
            }
        }, { passive: true });
    }

    const main = typeof document.querySelector === 'function' ? document.querySelector('main') : null;
    if (main) attachSmoothScroll(main);

    const panelBody = typeof document.querySelector === 'function' ? document.querySelector('.summary-panel-body') : null;
    if (panelBody) attachSmoothScroll(panelBody);

    // Isolate summary card scroll completely from main page (plates & info)
    const summaryCard = typeof document.querySelector === 'function' ? document.querySelector('.summary-panel-card') : null;
    if (summaryCard && panelBody) {
        summaryCard.addEventListener('wheel', (e) => {
            if (e.ctrlKey || e.metaKey) return;
            // Always prevent bubbling to <main> so the left section (placas) never moves
            e.stopPropagation();

            const maxScroll = (panelBody.scrollHeight || 0) - (panelBody.clientHeight || 0);
            if (maxScroll > 0) {
                let delta = e.deltaY;
                if (e.deltaMode === 1) delta *= 33;
                else if (e.deltaMode === 2) delta *= (panelBody.clientHeight || 400);

                panelBody.scrollTop = Math.max(0, Math.min(maxScroll, panelBody.scrollTop + delta));
            }
            if (typeof e.preventDefault === 'function') {
                e.preventDefault();
            }
        }, { passive: false });
    }
}

// ================= COLLAPSIBLE SIDEBAR ENGINE =================

function initSidebarState() {
    if (typeof window === 'undefined' || typeof localStorage === 'undefined' || typeof document === 'undefined') return;
    try {
        const isCollapsed = localStorage.getItem('sidebar_collapsed') === 'true';
        const sidebar = document.getElementById('app-sidebar');
        if (sidebar && isCollapsed) {
            sidebar.classList.add('sidebar-collapsed');
            updateSidebarToggleIcons(true);
        }
    } catch (e) {
        // Restricted storage guard
    }
}
window.initSidebarState = initSidebarState;

function toggleSidebar() {
    if (typeof document === 'undefined') return;
    const sidebar = document.getElementById('app-sidebar');
    if (!sidebar) return;

    const isCollapsed = sidebar.classList.toggle('sidebar-collapsed');
    try {
        if (typeof localStorage !== 'undefined') {
            localStorage.setItem('sidebar_collapsed', isCollapsed ? 'true' : 'false');
        }
    } catch (e) {}

    updateSidebarToggleIcons(isCollapsed);

    if (typeof refreshIcons === 'function') {
        refreshIcons();
    }
    if (typeof updateSummaryPanelHeight === 'function') {
        setTimeout(updateSummaryPanelHeight, 310);
    }
    if (typeof window !== 'undefined' && typeof window.dispatchEvent === 'function') {
        window.dispatchEvent(new CustomEvent('sidebar:toggle', { detail: { isCollapsed } }));
    }
}
window.toggleSidebar = toggleSidebar;

function toggleSidebarIfCollapsed() {
    if (typeof document === 'undefined') return;
    const sidebar = document.getElementById('app-sidebar');
    if (sidebar && sidebar.classList.contains('sidebar-collapsed')) {
        toggleSidebar();
    }
}
window.toggleSidebarIfCollapsed = toggleSidebarIfCollapsed;

function updateSidebarToggleIcons(isCollapsed) {
    if (typeof document === 'undefined') return;
    const sidebarBtn = document.getElementById('sidebar-toggle-btn');
    if (sidebarBtn) {
        sidebarBtn.setAttribute('title', isCollapsed ? 'Expandir barra lateral' : 'Recolher barra lateral');
        const icon = sidebarBtn.querySelector('i');
        if (icon) {
            icon.setAttribute('data-lucide', isCollapsed ? 'panel-left-open' : 'panel-left-close');
        }
    }
    const topbarBtns = [document.getElementById('topbar-sidebar-toggle'), document.getElementById('topbar-editor-sidebar-toggle')];
    topbarBtns.forEach(btn => {
        if (btn) {
            btn.setAttribute('title', isCollapsed ? 'Expandir barra lateral' : 'Recolher barra lateral');
        }
    });
    const brandInfo = document.querySelector('.brand-info');
    if (brandInfo) {
        brandInfo.setAttribute('title', isCollapsed ? 'Clique para expandir a barra lateral' : 'PrintCalc 3D');
    }
    if (typeof refreshIcons === 'function') {
        refreshIcons();
    }
}
window.updateSidebarToggleIcons = updateSidebarToggleIcons;

// ================= PRODUCTION FAILURE & SCRAP LOGGING =================

function openFailureModal(plateIdx) {
    const plate = state.currentPlates[plateIdx];
    if (!plate) return;

    document.getElementById('fail-plate-idx').value = plateIdx;
    document.getElementById('fail-plate-id').value = plate.id || '';
    document.getElementById('fail-plate-name').textContent = plate.name || `Placa ${plateIdx + 1}`;
    
    const timeH = Math.floor(plate.print_time_hours || 0);
    const timeM = Math.round(((plate.print_time_hours || 0) - timeH) * 60);
    const weight = plate.part_weight_g || 0;
    document.getElementById('fail-plate-specs').textContent = `Total previsto: ${(plate.print_time_hours || 0).toFixed(1)}h • ${weight.toFixed(1)}g`;

    const defaultLostH = Math.max(0, Math.floor((plate.print_time_hours || 0) / 2));
    const defaultLostM = Math.max(0, Math.round(((plate.print_time_hours || 0) / 2 - defaultLostH) * 60));
    document.getElementById('fail-time-h').value = defaultLostH;
    document.getElementById('fail-time-m').value = defaultLostM;

    document.getElementById('fail-filament-g').value = (weight > 0 ? (weight / 2).toFixed(1) : '0');
    document.getElementById('fail-reason').value = 'warping';
    document.getElementById('fail-notes').value = '';
    document.getElementById('fail-reprinted').checked = true;
    document.getElementById('fail-charge-client').checked = false;

    initFailureAssistantUI(plateIdx);
    updateLiveFailureCostPreview();
    document.getElementById('modal-failure').classList.remove('hidden');
    refreshIcons();
}

function closeFailureModal() {
    const modal = document.getElementById('modal-failure');
    if (modal) modal.classList.add('hidden');
    if (typeof toggleFailureAssistant === 'function') {
        toggleFailureAssistant(false);
    }
}

function fillFailureFullWeight() {
    const plateIdx = parseInt(document.getElementById('fail-plate-idx').value, 10);
    const plate = state.currentPlates[plateIdx];
    if (plate) {
        document.getElementById('fail-filament-g').value = (plate.part_weight_g || 0);
        updateLiveFailureCostPreview();
    }
}

function updateLiveFailureCostPreview() {
    const plateIdx = parseInt(document.getElementById('fail-plate-idx').value, 10);
    const plate = state.currentPlates[plateIdx];

    const h = parseInt(document.getElementById('fail-time-h').value, 10) || 0;
    const m = parseInt(document.getElementById('fail-time-m').value, 10) || 0;
    const lostHours = Math.max(0, h + (m / 60.0));
    const lostGrams = Math.max(0, parseLocaleFloat(document.getElementById('fail-filament-g').value, 0));

    const costInfo = calculateLocalFailureCost({
        lost_time_hours: lostHours,
        lost_filament_weight_g: lostGrams
    }, plate);

    const costTotalEl = document.getElementById('fail-cost-total');
    const costCalcEl = document.getElementById('fail-cost-calc-text');
    if (costTotalEl) costTotalEl.textContent = formatCurrency(costInfo.total_cost);
    if (costCalcEl) {
        costCalcEl.textContent = `Filamento: ${formatCurrency(costInfo.material_loss)} + Máquina: ${formatCurrency(costInfo.machine_loss)}`;
    }
}

async function submitPlateFailure(e) {
    if (e && e.preventDefault) e.preventDefault();
    const plateIdx = parseInt(document.getElementById('fail-plate-idx').value, 10);
    const plateIdStr = document.getElementById('fail-plate-id').value;
    const plateId = plateIdStr ? parseInt(plateIdStr, 10) : null;
    const plate = state.currentPlates[plateIdx];

    const h = parseInt(document.getElementById('fail-time-h').value, 10) || 0;
    const m = parseInt(document.getElementById('fail-time-m').value, 10) || 0;
    const lostHours = Math.max(0, h + (m / 60.0));
    const lostGrams = Math.max(0, parseLocaleFloat(document.getElementById('fail-filament-g').value, 0));
    const reason = document.getElementById('fail-reason').value;
    const notes = document.getElementById('fail-notes').value.trim();
    const reprinted = document.getElementById('fail-reprinted').checked;
    const chargedToClient = document.getElementById('fail-charge-client').checked;

    const failureObj = {
        plate_id: plateId,
        plate_idx: plateIdx,
        lost_time_hours: lostHours,
        lost_filament_weight_g: lostGrams,
        reason: reason,
        reason_notes: notes || null,
        reprinted: reprinted,
        charged_to_client: chargedToClient,
    };

    if (state.currentProject && state.currentProject.id && plateId) {
        try {
            const savedLog = await API.projects.addFailure(state.currentProject.id, failureObj);
            failureObj.id = savedLog.id;
            failureObj.calculated_cost = savedLog.calculated_cost;
            failureObj.calculated_material_cost = savedLog.calculated_material_cost;
            failureObj.calculated_machine_cost = savedLog.calculated_machine_cost;
            showToast('Falha registrada e salva no projeto!', 'success');
        } catch (err) {
            console.warn('Erro ao salvar falha via API direta, mantendo em memória:', err);
            showToast('Falha adicionada. Salve o projeto para persistir.', 'info');
        }
    } else {
        showToast('Falha registrada na placa! Salve o projeto para persistir no banco.', 'info');
    }

    if (!state.currentFailures) state.currentFailures = [];
    state.currentFailures.push(failureObj);

    closeFailureModal();
    renderPlates();
    recalcLiveSummary();
}

async function deleteFailureLog(plateIdx, failId, fIdx) {
    if (!confirm('Deseja realmente remover este registro de falha/refugo?')) return;

    if (failId && state.currentProject && state.currentProject.id) {
        try {
            await API.projects.deleteFailure(state.currentProject.id, failId);
            showToast('Registro de falha excluído.', 'success');
        } catch (err) {
            showToast('Erro ao excluir no servidor: ' + err.message, 'error');
            return;
        }
    }

    if (fIdx >= 0 && fIdx < state.currentFailures.length) {
        state.currentFailures.splice(fIdx, 1);
    } else if (failId) {
        state.currentFailures = state.currentFailures.filter(f => String(f.id) !== String(failId));
    }

    renderPlates();
    recalcLiveSummary();
}

function calculateLocalFailureCost(f, plate, printersMap = null, filamentsMap = null) {
    if (!printersMap) {
        printersMap = {};
        (state.printers || []).forEach(p => { printersMap[p.id] = p; });
    }
    if (!filamentsMap) {
        filamentsMap = {};
        (state.filaments || []).forEach(fil => { filamentsMap[fil.id] = fil; });
    }

    let costPerGram = 0.09;
    let machineRate = 2.0;

    if (plate) {
        const filament = plate.filament_id ? filamentsMap[plate.filament_id] : null;
        if (filament && filament.spool_weight_g > 0) {
            costPerGram = filament.spool_price / filament.spool_weight_g;
        } else if (plate.custom_filament_cost_per_g != null) {
            costPerGram = parseLocaleFloat(plate.custom_filament_cost_per_g, 0.09);
        }

        const printer = plate.printer_id ? printersMap[plate.printer_id] : null;
        if (printer) {
            machineRate = printer.machine_hourly_rate ?? 2.0;
        } else if (plate.custom_printer_hourly_rate != null) {
            machineRate = parseLocaleFloat(plate.custom_printer_hourly_rate, 2.0);
        }
    }

    const lostGrams = f.lost_filament_weight_g || 0;
    const lostHours = f.lost_time_hours || 0;
    const materialLoss = lostGrams * costPerGram;
    const machineLoss = lostHours * machineRate;
    const totalCost = materialLoss + machineLoss;

    return {
        cost_per_gram: costPerGram,
        machine_hourly_rate: machineRate,
        material_loss: materialLoss,
        machine_loss: machineLoss,
        total_cost: totalCost,
    };
}

function getReasonLabel(reason) {
    const map = {
        'warping': 'Descolamento da mesa / Warping',
        'nozzle_clog': 'Entupimento do Bico',
        'filament_runout': 'Falta/Quebra de Filamento',
        'layer_shift': 'Perda de Passos (Layer Shift)',
        'spaghetti': 'Spaghetti / Peça Soltou',
        'power_loss': 'Queda de Energia',
        'slicing_error': 'Erro de Fatiamento',
        'other': 'Outro Motivo'
    };
    return map[reason] || reason || 'Falha Desconhecida';
}

function escapeHtml(str) {
    if (!str) return '';
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
}

// ================= FAILURE LAYER ASSISTANT ENGINE =================

const failureAssistantState = {
    plateIdx: null,
    isOpen: false,
    analysis: null,
    currentLayer: 1,
    currentZ: 0.20,
};

function toggleFailureAssistant(forceOpen = null) {
    const body = document.getElementById('fail-assistant-body');
    const text = document.getElementById('fail-assistant-toggle-text');
    const chevron = document.getElementById('fail-assistant-chevron');
    if (!body) return;

    const isCurrentlyHidden = body.classList.contains('hidden');
    const shouldOpen = (forceOpen !== null) ? Boolean(forceOpen) : isCurrentlyHidden;

    if (shouldOpen) {
        body.classList.remove('hidden');
        if (text) text.textContent = 'Fechar Assistente';
        if (chevron) chevron.classList.add('rotate-180');
        failureAssistantState.isOpen = true;
    } else {
        body.classList.add('hidden');
        if (text) text.textContent = 'Abrir Assistente';
        if (chevron) chevron.classList.remove('rotate-180');
        failureAssistantState.isOpen = false;
    }
}

function initFailureAssistantUI(plateIdx) {
    failureAssistantState.plateIdx = plateIdx;
    const plate = state.currentPlates[plateIdx];

    setupFailureDropzoneListeners();

    // Check if plate already has layers analyzed in memory during plate creation
    if (plate && plate._layersAnalysis && plate._layersAnalysis.totalLayers > 0) {
        setFailureAssistantAnalysis(plate._layersAnalysis, plate._layersFileName || 'Arquivo da Placa');
        toggleFailureAssistant(true);
    } else {
        failureAssistantState.analysis = null;
        toggleFailureAssistant(false);
        const dropzone = document.getElementById('fail-file-dropzone');
        const controls = document.getElementById('fail-layer-controls');
        const fileLabel = document.getElementById('fail-file-label');
        if (dropzone) dropzone.classList.remove('hidden');
        if (controls) controls.classList.add('hidden');
        if (fileLabel) fileLabel.textContent = 'Carregar .gcode ou .3mf';
        const fileInput = document.getElementById('fail-file-input');
        if (fileInput) fileInput.value = '';
    }
}

let failureDropzoneInitialized = false;
function setupFailureDropzoneListeners() {
    if (failureDropzoneInitialized) return;
    const dropzone = document.getElementById('fail-file-dropzone');
    if (!dropzone) return;

    dropzone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropzone.classList.add('border-indigo-400', 'bg-indigo-950/40');
    });
    dropzone.addEventListener('dragleave', () => {
        dropzone.classList.remove('border-indigo-400', 'bg-indigo-950/40');
    });
    dropzone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropzone.classList.remove('border-indigo-400', 'bg-indigo-950/40');
        if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length > 0) {
            handleFailureAssistantFile({ target: { files: e.dataTransfer.files } });
        }
    });
    failureDropzoneInitialized = true;
}

async function handleFailureAssistantFile(event) {
    const file = event.target.files ? event.target.files[0] : null;
    if (!file) return;

    const plateIdx = parseInt(document.getElementById('fail-plate-idx').value, 10);
    const plate = state.currentPlates[plateIdx];
    const totalWeight = plate ? (plate.part_weight_g || 0) : 0;
    const totalHours = plate ? (plate.print_time_hours || 0) : 0;

    const fileLabel = document.getElementById('fail-file-label');
    if (fileLabel) fileLabel.textContent = 'Processando camadas...';

    try {
        const analyzeFn = (typeof analyzeFailureFile === 'function') ? analyzeFailureFile : (typeof window !== 'undefined' ? window.analyzeFailureFile : null);
        if (!analyzeFn) {
            throw new Error('Módulo de análise de falhas não carregado.');
        }

        const analysis = await analyzeFn(file, plateIdx + 1, totalWeight, totalHours);
        if (!analysis || analysis.totalLayers === 0) {
            throw new Error('Não foi possível identificar camadas de impressão neste arquivo.');
        }

        // Cache on plate in memory so reopening is instant during the session
        if (plate) {
            plate._layersAnalysis = analysis;
            plate._layersFileName = file.name;
        }

        setFailureAssistantAnalysis(analysis, file.name);
        showToast(`Arquivo processado: ${analysis.totalLayers} camadas indexadas!`, 'success');
    } catch (err) {
        if (fileLabel) fileLabel.textContent = 'Carregar .gcode ou .3mf';
        showToast('Erro ao analisar arquivo: ' + err.message, 'error');
    }
}

function setFailureAssistantAnalysis(analysis, fileName) {
    failureAssistantState.analysis = analysis;
    const dropzone = document.getElementById('fail-file-dropzone');
    const controls = document.getElementById('fail-layer-controls');
    if (dropzone) dropzone.classList.add('hidden');
    if (controls) controls.classList.remove('hidden');

    const fnEl = document.getElementById('fail-analyzed-filename');
    if (fnEl) fnEl.textContent = fileName || 'Arquivo analisado';

    const statsEl = document.getElementById('fail-analyzed-stats');
    if (statsEl) statsEl.textContent = `${analysis.totalLayers} camadas • ${analysis.maxZ.toFixed(2)} mm`;

    const slider = document.getElementById('fail-layer-slider');
    if (slider) {
        slider.min = 1;
        slider.max = analysis.totalLayers;
        const defaultMidLayer = Math.max(1, Math.floor(analysis.totalLayers / 2));
        slider.value = defaultMidLayer;
        failureAssistantState.currentLayer = defaultMidLayer;
    }

    const maxHint = document.getElementById('fail-max-layer-hint');
    if (maxHint) maxHint.textContent = `/ ${analysis.totalLayers}`;

    const maxLabel = document.getElementById('fail-slider-max-label');
    if (maxLabel) maxLabel.textContent = `Camada ${analysis.totalLayers}`;

    updateFailureAssistantCalculations(failureAssistantState.currentLayer);
    refreshIcons();
}

function updateFailureAssistantCalculations(layerNum) {
    if (!failureAssistantState.analysis) return;
    const loss = failureAssistantState.analysis.getLossAtLayer(layerNum);

    failureAssistantState.currentLayer = loss.layer;
    failureAssistantState.currentZ = loss.z;

    const layerInput = document.getElementById('fail-input-layer');
    if (layerInput && parseInt(layerInput.value, 10) !== loss.layer) {
        layerInput.value = loss.layer;
    }

    const zInput = document.getElementById('fail-input-z');
    if (zInput && parseFloat(zInput.value) !== loss.z) {
        zInput.value = loss.z.toFixed(2);
    }

    const slider = document.getElementById('fail-layer-slider');
    if (slider && parseInt(slider.value, 10) !== loss.layer) {
        slider.value = loss.layer;
    }

    const sliderLabel = document.getElementById('fail-slider-layer-label');
    if (sliderLabel) {
        sliderLabel.textContent = `Camada ${loss.layer} (${loss.percent}%)`;
    }

    const filamentEl = document.getElementById('fail-calc-filament');
    if (filamentEl) {
        filamentEl.textContent = `${loss.weightG.toFixed(1)} g (${loss.percent}%)`;
    }

    const timeEl = document.getElementById('fail-calc-time');
    if (timeEl) {
        timeEl.textContent = `${loss.hours}h ${String(loss.minutes).padStart(2, '0')}m`;
    }
}

function onFailureLayerInput(val) {
    if (!failureAssistantState.analysis) return;
    const layer = parseInt(val, 10) || 1;
    updateFailureAssistantCalculations(layer);
}

function onFailureZInput(val) {
    if (!failureAssistantState.analysis) return;
    const z = parseFloat(val) || 0;
    const loss = failureAssistantState.analysis.getLossAtZ(z);
    updateFailureAssistantCalculations(loss.layer);
}

function onFailureLayerSlider(val) {
    if (!failureAssistantState.analysis) return;
    const layer = parseInt(val, 10) || 1;
    updateFailureAssistantCalculations(layer);
}

function applyFailureCalculatedLoss() {
    if (!failureAssistantState.analysis) return;
    const loss = failureAssistantState.analysis.getLossAtLayer(failureAssistantState.currentLayer);

    const timeHEl = document.getElementById('fail-time-h');
    const timeMEl = document.getElementById('fail-time-m');
    const filGEl = document.getElementById('fail-filament-g');

    if (timeHEl) timeHEl.value = loss.hours;
    if (timeMEl) timeMEl.value = loss.minutes;
    if (filGEl) filGEl.value = loss.weightG.toFixed(1);

    updateLiveFailureCostPreview();
    showToast(`Perda da camada ${loss.layer} aplicada: ${loss.weightG.toFixed(1)}g e ${loss.hours}h ${loss.minutes}m!`, 'success');
}

window.openFailureModal = openFailureModal;
window.closeFailureModal = closeFailureModal;
window.fillFailureFullWeight = fillFailureFullWeight;
window.updateLiveFailureCostPreview = updateLiveFailureCostPreview;
window.submitPlateFailure = submitPlateFailure;
window.deleteFailureLog = deleteFailureLog;
window.calculateLocalFailureCost = calculateLocalFailureCost;
window.getReasonLabel = getReasonLabel;
window.escapeHtml = escapeHtml;

window.toggleFailureAssistant = toggleFailureAssistant;
window.initFailureAssistantUI = initFailureAssistantUI;
window.handleFailureAssistantFile = handleFailureAssistantFile;
window.setFailureAssistantAnalysis = setFailureAssistantAnalysis;
window.updateFailureAssistantCalculations = updateFailureAssistantCalculations;
window.onFailureLayerInput = onFailureLayerInput;
window.onFailureZInput = onFailureZInput;
window.onFailureLayerSlider = onFailureLayerSlider;
window.applyFailureCalculatedLoss = applyFailureCalculatedLoss;

// ================= PLATE BATCH CALCULATOR MODAL =================

const batchModalState = {
    targetPlateIdx: null,
    targetUnits: 100,
};

function openPlateBatchModal(targetIdx = null) {
    batchModalState.targetPlateIdx = (targetIdx !== null && targetIdx !== undefined && targetIdx >= 0) ? targetIdx : null;

    const modal = document.getElementById('modal-plate-batch');
    if (!modal) return;

    const targetInput = document.getElementById('batch-target-units');
    if (targetInput) {
        if (!targetInput.value || parseInt(targetInput.value, 10) <= 0) {
            targetInput.value = batchModalState.targetUnits || 100;
        } else {
            batchModalState.targetUnits = parseInt(targetInput.value, 10) || 100;
        }
    }

    const titleEl = document.getElementById('modal-batch-title');
    if (titleEl) {
        if (batchModalState.targetPlateIdx !== null && state.currentPlates[batchModalState.targetPlateIdx]) {
            const p = state.currentPlates[batchModalState.targetPlateIdx];
            titleEl.textContent = `Calculadora de Lote — #${batchModalState.targetPlateIdx + 1} ${p.name || 'Placa'}`;
        } else {
            titleEl.textContent = 'Calculadora de Lotes & Cópias';
        }
    }

    renderBatchModalPlates();
    modal.classList.remove('hidden');
    refreshIcons();
}

function closePlateBatchModal() {
    const modal = document.getElementById('modal-plate-batch');
    if (modal) modal.classList.add('hidden');
}

function setBatchTargetUnits(units) {
    const input = document.getElementById('batch-target-units');
    if (input) {
        input.value = units;
        updateBatchModalCalculations();
    }
}

function updateBatchModalCalculations() {
    const input = document.getElementById('batch-target-units');
    const units = Math.max(1, parseInt(input?.value, 10) || 1);
    batchModalState.targetUnits = units;
    renderBatchModalPlates();
}

function renderBatchModalPlates() {
    const container = document.getElementById('batch-plates-list');
    if (!container) return;

    const targetUnits = Math.max(1, parseInt(document.getElementById('batch-target-units')?.value, 10) || batchModalState.targetUnits || 100);

    if (!state.currentPlates || state.currentPlates.length === 0) {
        container.innerHTML = `
            <div class="text-center py-6 text-slate-500 text-xs">
                Nenhuma placa cadastrada neste projeto.
            </div>
        `;
        return;
    }

    container.innerHTML = state.currentPlates.map((plate, idx) => {
        const isTarget = (batchModalState.targetPlateIdx === idx);
        const partsPerPlate = Math.max(1, parseInt(plate.parts_per_plate, 10) || 1);
        const copies = Math.ceil(targetUnits / partsPerPlate);
        const totalProduced = copies * partsPerPlate;
        const surplus = totalProduced - targetUnits;

        return `
            <div class="p-3 rounded-xl border ${isTarget ? 'bg-indigo-950/30 border-indigo-500/50 shadow-sm' : 'bg-slate-900/40 border-slate-800'} space-y-2 transition-all">
                <div class="flex items-center justify-between gap-2">
                    <div class="flex items-center gap-2 min-w-0">
                        <span class="w-5 h-5 rounded-md bg-blue-600/20 text-blue-400 font-bold text-[10px] flex items-center justify-center border border-blue-500/30 font-mono shrink-0">
                            #${idx + 1}
                        </span>
                        <span class="text-xs font-bold text-white truncate">${escapeHtml(plate.name || `Placa ${idx + 1}`)}</span>
                        ${isTarget ? `<span class="px-1.5 py-0.5 rounded text-[9px] font-semibold bg-indigo-500/20 text-indigo-300 border border-indigo-500/40">Foco</span>` : ''}
                    </div>
                    <span class="text-[11px] text-slate-400 font-numeric shrink-0">
                        Atual: <strong class="text-slate-200">${plate.quantity || 1}x</strong>
                    </span>
                </div>

                <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5 items-center">
                    <div>
                        <label class="block text-[10px] text-slate-400 mb-1 font-medium">Peças que cabem em 1 mesa impressa:</label>
                        <div class="relative">
                            <input type="number" min="1" step="1" id="batch-parts-input-${idx}" value="${partsPerPlate}" oninput="handleBatchPartsChange(${idx}, this.value)" class="w-full px-2.5 py-1.5 bg-slate-800 border border-slate-700 rounded-lg text-xs text-white font-numeric focus:outline-none focus:border-indigo-500" placeholder="1">
                            <span class="absolute right-2.5 top-1.5 text-[10px] text-slate-500 pointer-events-none">peças/mesa</span>
                        </div>
                    </div>

                    <div class="p-2 bg-slate-800/60 rounded-lg border border-slate-700/60 flex items-center justify-between">
                        <div>
                            <span class="text-[9px] uppercase tracking-wider text-slate-400 font-bold block">Necessário</span>
                            <span class="text-xs font-bold font-numeric text-indigo-300">
                                ${copies} ${copies === 1 ? 'impressão' : 'impressões'}
                            </span>
                        </div>
                        <div class="text-right">
                            <span class="text-[9px] text-slate-400 block font-numeric">Rende: <strong class="text-emerald-400 font-bold">${totalProduced} un</strong></span>
                            ${surplus > 0 ? `<span class="text-[9px] text-slate-500 font-numeric">(+${surplus} sobra)</span>` : `<span class="text-[9px] text-slate-500 font-numeric">(exato)</span>`}
                        </div>
                    </div>
                </div>

                ${isTarget ? `
                    <div class="flex justify-end pt-1">
                        <button type="button" onclick="applySinglePlateBatchCopy(${idx}, ${copies}, ${partsPerPlate})" class="px-2.5 py-1 bg-indigo-600/30 hover:bg-indigo-600/50 text-indigo-200 text-[11px] font-semibold rounded-lg border border-indigo-500/40 transition-all flex items-center gap-1">
                            <i data-lucide="check" class="w-3 h-3"></i> Aplicar apenas nesta placa (${copies}x)
                        </button>
                    </div>
                ` : ''}
            </div>
        `;
    }).join('');

    const actionBtnContainer = document.getElementById('batch-modal-action-buttons');
    if (actionBtnContainer) {
        actionBtnContainer.innerHTML = `
            <button type="button" onclick="applyCalculatedBatchCopies()" class="px-5 py-2 bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 text-white rounded-xl text-xs font-bold shadow-md shadow-blue-600/20 hover:shadow-blue-500/30 transition-all flex items-center gap-1.5">
                <i data-lucide="check" class="w-4 h-4"></i> Aplicar Cópias a Todas as Placas
            </button>
        `;
    }

    refreshIcons();
}

function handleBatchPartsChange(idx, val) {
    const parts = Math.max(1, parseInt(val, 10) || 1);
    if (state.currentPlates[idx]) {
        state.currentPlates[idx].parts_per_plate = parts;
    }
    renderBatchModalPlates();
}

function applySinglePlateBatchCopy(idx, copies, partsPerPlate) {
    if (state.currentPlates[idx]) {
        state.currentPlates[idx].quantity = Math.max(1, copies);
        state.currentPlates[idx].parts_per_plate = Math.max(1, partsPerPlate);
        renderPlates();
        recalcLiveSummary();
        showToast(`Placa #${idx + 1} configurada para ${copies} impressões!`, 'success');
        closePlateBatchModal();
    }
}

function applyCalculatedBatchCopies() {
    const targetUnits = Math.max(1, parseInt(document.getElementById('batch-target-units')?.value, 10) || batchModalState.targetUnits || 100);

    state.currentPlates.forEach((plate) => {
        const partsPerPlate = Math.max(1, parseInt(plate.parts_per_plate, 10) || 1);
        const copies = Math.ceil(targetUnits / partsPerPlate);
        plate.quantity = Math.max(1, copies);
    });

    renderPlates();
    recalcLiveSummary();
    showToast(`Cópias calculadas com sucesso para o lote de ${targetUnits} peças!`, 'success');
    closePlateBatchModal();
}

function applyQuickBatchMultiplier(factor) {
    factor = Math.max(1, parseInt(factor, 10) || 1);

    if (factor === 1) {
        state.currentPlates.forEach(p => { p.quantity = 1; });
        showToast('Todas as placas foram redefinidas para 1 cópia.', 'info');
    } else {
        state.currentPlates.forEach(p => {
            p.quantity = Math.max(1, (p.quantity || 1) * factor);
        });
        showToast(`Quantidades multiplicadas por ${factor}x com sucesso!`, 'success');
    }

    renderPlates();
    recalcLiveSummary();
    renderBatchModalPlates();
}

window.openPlateBatchModal = openPlateBatchModal;
window.closePlateBatchModal = closePlateBatchModal;
window.setBatchTargetUnits = setBatchTargetUnits;
window.updateBatchModalCalculations = updateBatchModalCalculations;
window.renderBatchModalPlates = renderBatchModalPlates;
window.handleBatchPartsChange = handleBatchPartsChange;
window.applySinglePlateBatchCopy = applySinglePlateBatchCopy;
window.applyCalculatedBatchCopies = applyCalculatedBatchCopies;
window.applyQuickBatchMultiplier = applyQuickBatchMultiplier;

// ================= INITIALIZATION =================

// ==========================================================================
// REPORTS & BUSINESS INTELLIGENCE (BI) MODULE
// ==========================================================================

function updateReportPeriodUI() {
    const chips = document.querySelectorAll('#rep-period-presets .period-chip');
    chips.forEach(chip => {
        if (chip.dataset.repPreset === state.reportFilter.preset) {
            chip.classList.add('period-chip-active', 'bg-blue-600', 'text-white');
            chip.classList.remove('bg-slate-800', 'text-slate-300');
        } else {
            chip.classList.remove('period-chip-active', 'bg-blue-600', 'text-white');
            chip.classList.add('bg-slate-800', 'text-slate-300');
        }
    });
    const startInp = document.getElementById('rep-start-date');
    const endInp = document.getElementById('rep-end-date');
    if (startInp) startInp.value = state.reportFilter.startDate || '';
    if (endInp) endInp.value = state.reportFilter.endDate || '';

    const dateFieldSel = document.getElementById('rep-date-field');
    if (dateFieldSel) dateFieldSel.value = state.reportFilter.dateField || 'created_at';
}

function setReportPeriod(preset) {
    state.reportFilter.preset = preset;
    const { startDate, endDate } = calculatePresetDates(preset);
    state.reportFilter.startDate = startDate;
    state.reportFilter.endDate = endDate;
    loadReportsView();
}

function applyReportCustomDates() {
    const startInp = document.getElementById('rep-start-date');
    const endInp = document.getElementById('rep-end-date');
    state.reportFilter.preset = 'custom';
    state.reportFilter.startDate = startInp ? startInp.value : '';
    state.reportFilter.endDate = endInp ? endInp.value : '';
    loadReportsView();
}

function applyReportDateField() {
    const sel = document.getElementById('rep-date-field');
    state.reportFilter.dateField = sel ? sel.value : 'created_at';
    loadReportsView();
}

async function loadReportsView() {
    if (!state.reportFilter.startDate && state.reportFilter.preset === 'this_month') {
        const { startDate, endDate } = calculatePresetDates('this_month');
        state.reportFilter.startDate = startDate;
        state.reportFilter.endDate = endDate;
    }
    try {
        const params = {};
        if (state.reportFilter.startDate) params.start_date = state.reportFilter.startDate;
        if (state.reportFilter.endDate) params.end_date = state.reportFilter.endDate;
        if (state.reportFilter.dateField) params.date_field = state.reportFilter.dateField;
        if (state.reportFilter.preset) params.preset = state.reportFilter.preset;
        state.reportData = await API.reports.getDetailed(params);
    } catch (e) {
        console.warn("Erro ao buscar dados de relatórios:", e);
        state.reportData = null;
    }
    renderReports();
    updateReportPeriodUI();
}

function destroyReportCharts() {
    if (state.reportCharts) {
        for (const k of Object.keys(state.reportCharts)) {
            if (state.reportCharts[k]) {
                try {
                    state.reportCharts[k].destroy();
                } catch (e) {
                    console.warn("Erro ao destruir gráfico de relatório:", e);
                }
                state.reportCharts[k] = null;
            }
        }
    }
}

function renderReports() {
    const rep = state.reportData;
    const fin = rep ? rep.financial : null;
    const fail = rep ? rep.failures : null;

    // 1. Executive Summary Cards
    const revApprovedEl = document.getElementById('rep-revenue-approved');
    const revCountEl = document.getElementById('rep-approved-count-label');
    const pipeRevEl = document.getElementById('rep-pipeline-revenue');
    const netProfitEl = document.getElementById('rep-net-profit');
    const marginEl = document.getElementById('rep-margin-percent');
    const avgTicketEl = document.getElementById('rep-avg-ticket');

    if (revApprovedEl) revApprovedEl.textContent = formatCurrency(fin ? fin.revenue_approved : 0);
    if (revCountEl) {
        const cnt = fin ? fin.approved_projects_count : 0;
        revCountEl.innerHTML = `<i data-lucide="check-circle" class="w-3 h-3 text-emerald-400"></i> ${cnt} ${cnt === 1 ? 'projeto aprovado' : 'projetos aprovados'}`;
    }
    if (pipeRevEl) pipeRevEl.textContent = formatCurrency(fin ? fin.pipeline_revenue : 0);
    if (netProfitEl) netProfitEl.textContent = formatCurrency(fin ? fin.net_profit : 0);
    if (marginEl) {
        const m = fin ? fin.avg_profit_margin_percent : 0;
        marginEl.innerHTML = `<i data-lucide="percent" class="w-3 h-3 text-teal-400"></i> Margem média: ${m.toFixed(1)}%`;
    }
    if (avgTicketEl) avgTicketEl.textContent = formatCurrency(fin ? fin.avg_ticket : 0);

    // 2. Cost Structure Breakdown
    const baseCostEl = document.getElementById('rep-total-base-cost');
    const costMatEl = document.getElementById('rep-cost-material');
    const costEnergyEl = document.getElementById('rep-cost-energy');
    const costMachEl = document.getElementById('rep-cost-machine');
    const costLaborEl = document.getElementById('rep-cost-labor');
    const costBomEl = document.getElementById('rep-cost-bom');
    const costOverEl = document.getElementById('rep-cost-overhead');
    const taxEl = document.getElementById('rep-tax-amount');
    const discEl = document.getElementById('rep-discount-amount');

    if (baseCostEl) baseCostEl.textContent = `Custo Base Total: ${formatCurrency(fin ? fin.total_base_cost : 0)}`;
    if (costMatEl) costMatEl.textContent = formatCurrency(fin ? fin.material_cost : 0);
    if (costEnergyEl) costEnergyEl.textContent = formatCurrency(fin ? fin.energy_cost : 0);
    if (costMachEl) costMachEl.textContent = formatCurrency(fin ? fin.machine_cost : 0);
    if (costLaborEl) costLaborEl.textContent = formatCurrency(fin ? fin.labor_cost : 0);
    if (costBomEl) costBomEl.textContent = formatCurrency(fin ? fin.bom_cost : 0);
    if (costOverEl) costOverEl.textContent = formatCurrency(fin ? fin.overhead_cost : 0);
    if (taxEl) taxEl.textContent = formatCurrency(fin ? fin.total_tax : 0);
    if (discEl) discEl.textContent = formatCurrency(fin ? fin.total_discount : 0);

    // 3. Badges
    const machBadge = document.getElementById('rep-total-machine-hours-badge');
    const matBadge = document.getElementById('rep-total-materials-kg-badge');
    const scrapBadge = document.getElementById('rep-scrap-cost-badge');

    const totalHours = rep && rep.printers ? rep.printers.reduce((acc, p) => acc + p.print_hours, 0) : 0;
    const totalMatKg = rep && rep.materials ? rep.materials.reduce((acc, m) => acc + m.weight_kg, 0) : 0;
    const totalScrapCost = fail ? fail.total_scrap_cost : 0;

    if (machBadge) machBadge.textContent = `${totalHours.toFixed(1)} h totais`;
    if (matBadge) matBadge.textContent = `${totalMatKg.toFixed(2)} kg totais`;
    if (scrapBadge) scrapBadge.textContent = `${formatCurrency(totalScrapCost)} perdidos`;

    // 4. Render Charts
    destroyReportCharts();
    renderReportPrintersChart(rep ? rep.printers : []);
    renderReportMaterialsChart(rep ? rep.materials : []);
    renderReportFailuresChart(fail ? fail.reasons : []);
    renderReportClientsChart(rep ? rep.clients : []);

    // 5. Render Tables
    renderReportProjectsTable(rep ? rep.projects : []);
    renderReportPrintersTable(rep ? rep.printers : []);
    renderReportMaterialsTable(rep ? rep.materials : []);
    renderReportFailuresTable(fail ? fail.reasons : []);

    refreshIcons();
}

function renderReportPrintersChart(printers) {
    const canvas = document.getElementById('chart-rep-printers');
    const empty = document.getElementById('chart-rep-printers-empty');
    if (!canvas || !window.Chart) return;

    const activePrinters = (printers || []).filter(p => p.print_hours > 0);
    if (activePrinters.length === 0) {
        canvas.classList.add('hidden');
        if (empty) empty.classList.remove('hidden');
        return;
    }
    canvas.classList.remove('hidden');
    if (empty) empty.classList.add('hidden');

    state.reportCharts.printers = new Chart(canvas, {
        type: 'bar',
        data: {
            labels: activePrinters.map(p => p.name),
            datasets: [{
                label: 'Horas Rodadas (h)',
                data: activePrinters.map(p => p.print_hours),
                backgroundColor: 'rgba(59, 130, 246, 0.8)',
                borderColor: '#3b82f6',
                borderWidth: 1,
                borderRadius: 6,
            }]
        },
        options: {
            indexAxis: 'y',
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: (ctx) => `${ctx.parsed.x.toFixed(1)} h de máquina`
                    }
                }
            },
            scales: {
                x: {
                    grid: { color: 'rgba(51, 65, 85, 0.25)' },
                    ticks: { color: '#94a3b8', font: { family: 'JetBrains Mono', size: 10 } }
                },
                y: {
                    grid: { display: false },
                    ticks: { color: '#cbd5e1', font: { size: 11, weight: '500' } }
                }
            }
        }
    });
}

function renderReportMaterialsChart(materials) {
    const canvas = document.getElementById('chart-rep-materials');
    const empty = document.getElementById('chart-rep-materials-empty');
    if (!canvas || !window.Chart) return;

    const activeMats = (materials || []).filter(m => m.weight_g > 0);
    if (activeMats.length === 0) {
        canvas.classList.add('hidden');
        if (empty) empty.classList.remove('hidden');
        return;
    }
    canvas.classList.remove('hidden');
    if (empty) empty.classList.add('hidden');

    // Aggregate by polymer material (PLA, PETG, ABS, TPU, Resina)
    const polyMap = {};
    activeMats.forEach(m => {
        const poly = m.material || 'Outros';
        polyMap[poly] = (polyMap[poly] || 0) + m.weight_g;
    });

    const polyLabels = Object.keys(polyMap);
    const polyData = Object.values(polyMap);
    const polyColors = [
        '#10b981', '#3b82f6', '#f59e0b', '#ec4899', '#8b5cf6', '#06b6d4', '#64748b'
    ];

    state.reportCharts.materials = new Chart(canvas, {
        type: 'doughnut',
        data: {
            labels: polyLabels,
            datasets: [{
                data: polyData,
                backgroundColor: polyColors.slice(0, polyLabels.length),
                borderColor: '#151d2e',
                borderWidth: 3,
                hoverOffset: 6,
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: 'right',
                    labels: { color: '#cbd5e1', font: { size: 11 }, boxWidth: 12 }
                },
                tooltip: {
                    callbacks: {
                        label: (ctx) => {
                            const g = ctx.parsed;
                            const kg = (g / 1000.0).toFixed(2);
                            return ` ${ctx.label}: ${kg} kg (${g.toFixed(0)} g)`;
                        }
                    }
                }
            },
            cutout: '62%'
        }
    });
}

function renderReportFailuresChart(reasons) {
    const canvas = document.getElementById('chart-rep-failures');
    const empty = document.getElementById('chart-rep-failures-empty');
    if (!canvas || !window.Chart) return;

    const activeReasons = (reasons || []).filter(r => r.total_cost > 0 || r.count > 0);
    if (activeReasons.length === 0) {
        canvas.classList.add('hidden');
        if (empty) empty.classList.remove('hidden');
        return;
    }
    canvas.classList.remove('hidden');
    if (empty) empty.classList.add('hidden');

    state.reportCharts.failures = new Chart(canvas, {
        type: 'bar',
        data: {
            labels: activeReasons.map(r => r.reason_label.split('(')[0].trim()),
            datasets: [{
                label: 'Prejuízo (R$)',
                data: activeReasons.map(r => r.total_cost),
                backgroundColor: 'rgba(244, 63, 94, 0.8)',
                borderColor: '#f43f5e',
                borderWidth: 1,
                borderRadius: 6,
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: (ctx) => {
                            const r = activeReasons[ctx.dataIndex];
                            return ` Prejuízo: ${formatCurrency(r.total_cost)} (${r.count} falhas, ${r.lost_time_hours.toFixed(1)}h)`;
                        }
                    }
                }
            },
            scales: {
                x: {
                    grid: { display: false },
                    ticks: { color: '#cbd5e1', font: { size: 10 } }
                },
                y: {
                    grid: { color: 'rgba(51, 65, 85, 0.25)' },
                    ticks: {
                        color: '#94a3b8',
                        font: { family: 'JetBrains Mono', size: 10 },
                        callback: (v) => `R$ ${v}`
                    }
                }
            }
        }
    });
}

function renderReportClientsChart(clients) {
    const canvas = document.getElementById('chart-rep-clients');
    const empty = document.getElementById('chart-rep-clients-empty');
    if (!canvas || !window.Chart) return;

    const top5 = (clients || []).filter(c => c.total_revenue > 0).slice(0, 5);
    if (top5.length === 0) {
        canvas.classList.add('hidden');
        if (empty) empty.classList.remove('hidden');
        return;
    }
    canvas.classList.remove('hidden');
    if (empty) empty.classList.add('hidden');

    state.reportCharts.clients = new Chart(canvas, {
        type: 'bar',
        data: {
            labels: top5.map(c => c.client_name),
            datasets: [{
                label: 'Faturamento Fechado (R$)',
                data: top5.map(c => c.approved_revenue),
                backgroundColor: 'rgba(245, 158, 11, 0.8)',
                borderColor: '#f59e0b',
                borderWidth: 1,
                borderRadius: 6,
            }]
        },
        options: {
            indexAxis: 'y',
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: (ctx) => ` Faturamento: ${formatCurrency(ctx.parsed.x)}`
                    }
                }
            },
            scales: {
                x: {
                    grid: { color: 'rgba(51, 65, 85, 0.25)' },
                    ticks: {
                        color: '#94a3b8',
                        font: { family: 'JetBrains Mono', size: 10 },
                        callback: (v) => `R$ ${v}`
                    }
                },
                y: {
                    grid: { display: false },
                    ticks: { color: '#cbd5e1', font: { size: 11, weight: '500' } }
                }
            }
        }
    });
}

function switchReportTab(tab) {
    state.reportFilter.activeTab = tab;
    const tabs = ['projects', 'printers', 'materials', 'failures'];
    tabs.forEach(t => {
        const btn = document.getElementById(`rep-tab-btn-${t}`);
        const content = document.getElementById(`rep-tab-content-${t}`);
        if (t === tab) {
            if (btn) {
                btn.classList.add('active', 'text-blue-400');
                btn.classList.remove('text-slate-400');
            }
            if (content) content.classList.remove('hidden');
        } else {
            if (btn) {
                btn.classList.remove('active', 'text-blue-400');
                btn.classList.add('text-slate-400');
            }
            if (content) content.classList.add('hidden');
        }
    });
}

function renderReportProjectsTable(projects) {
    const container = document.getElementById('rep-tab-content-projects');
    if (!container) return;

    if (!projects || projects.length === 0) {
        container.innerHTML = `
            <div class="p-8 text-center text-slate-500 text-xs">
                <i data-lucide="folder" class="w-8 h-8 mx-auto mb-2 opacity-40"></i>
                Nenhum projeto encontrado para o período selecionado.
            </div>
        `;
        return;
    }

    const rows = projects.map(p => {
        const stLabel = formatStatusBadge(p.status);
        const dt = p.created_at ? formatDateBr(p.created_at.slice(0, 10)) : '-';
        return `
            <tr class="border-b border-slate-800/60 hover:bg-slate-800/30 transition-colors">
                <td class="px-4 py-3 text-xs font-semibold text-white whitespace-nowrap">
                    <button type="button" onclick="openProject(${p.id})" class="text-blue-400 hover:text-blue-300 font-bold hover:underline">
                        ${escapeHtml(p.name)}
                    </button>
                </td>
                <td class="px-4 py-3 text-xs text-slate-300 whitespace-nowrap">${escapeHtml(p.client_name || '-')}</td>
                <td class="px-4 py-3 whitespace-nowrap">${stLabel}</td>
                <td class="px-4 py-3 text-xs font-mono text-slate-400 whitespace-nowrap">${dt}</td>
                <td class="px-4 py-3 text-xs font-mono text-slate-300 text-right whitespace-nowrap">${p.total_print_time_hours.toFixed(1)} h</td>
                <td class="px-4 py-3 text-xs font-mono text-slate-300 text-right whitespace-nowrap">${p.total_filament_weight_g.toFixed(0)} g</td>
                <td class="px-4 py-3 text-xs font-mono text-emerald-400 text-right whitespace-nowrap font-bold">${formatCurrency(p.net_profit)}</td>
                <td class="px-4 py-3 text-xs font-mono text-white text-right whitespace-nowrap font-extrabold">${formatCurrency(p.final_price)}</td>
            </tr>
        `;
    }).join('');

    container.innerHTML = `
        <table class="w-full text-left border-collapse">
            <thead>
                <tr class="border-b border-slate-800 text-[11px] font-bold text-slate-400 uppercase tracking-wider bg-slate-900/50">
                    <th class="px-4 py-2.5">Projeto</th>
                    <th class="px-4 py-2.5">Cliente</th>
                    <th class="px-4 py-2.5">Status</th>
                    <th class="px-4 py-2.5">Data</th>
                    <th class="px-4 py-2.5 text-right">Horas</th>
                    <th class="px-4 py-2.5 text-right">Peso</th>
                    <th class="px-4 py-2.5 text-right">Lucro Líquido</th>
                    <th class="px-4 py-2.5 text-right">Preço Final</th>
                </tr>
            </thead>
            <tbody>${rows}</tbody>
        </table>
    `;
}

function renderReportPrintersTable(printers) {
    const container = document.getElementById('rep-tab-content-printers');
    if (!container) return;

    if (!printers || printers.length === 0) {
        container.innerHTML = `
            <div class="p-8 text-center text-slate-500 text-xs">
                <i data-lucide="printer" class="w-8 h-8 mx-auto mb-2 opacity-40"></i>
                Nenhuma impressora rodou no período selecionado.
            </div>
        `;
        return;
    }

    const rows = printers.map(p => `
        <tr class="border-b border-slate-800/60 hover:bg-slate-800/30 transition-colors">
            <td class="px-4 py-3 text-xs font-bold text-white whitespace-nowrap">${escapeHtml(p.name)}</td>
            <td class="px-4 py-3 text-xs text-slate-400 whitespace-nowrap">${escapeHtml(p.model || '-')}</td>
            <td class="px-4 py-3 text-xs font-mono text-blue-300 font-bold text-right whitespace-nowrap">${p.print_hours.toFixed(1)} h</td>
            <td class="px-4 py-3 text-xs font-mono text-slate-300 text-right whitespace-nowrap">${p.plates_count}</td>
            <td class="px-4 py-3 text-xs font-mono text-yellow-300 text-right whitespace-nowrap">${formatCurrency(p.energy_cost)}</td>
            <td class="px-4 py-3 text-xs font-mono text-slate-300 text-right whitespace-nowrap">${formatCurrency(p.depreciation_cost)}</td>
            <td class="px-4 py-3 text-xs font-mono text-slate-300 text-right whitespace-nowrap">${formatCurrency(p.maintenance_cost)}</td>
            <td class="px-4 py-3 text-xs font-mono text-white font-extrabold text-right whitespace-nowrap">${formatCurrency(p.total_cost)}</td>
            <td class="px-4 py-3 text-xs font-mono text-blue-400 text-right whitespace-nowrap">${p.utilization_percent.toFixed(1)}%</td>
        </tr>
    `).join('');

    container.innerHTML = `
        <table class="w-full text-left border-collapse">
            <thead>
                <tr class="border-b border-slate-800 text-[11px] font-bold text-slate-400 uppercase tracking-wider bg-slate-900/50">
                    <th class="px-4 py-2.5">Máquina</th>
                    <th class="px-4 py-2.5">Modelo</th>
                    <th class="px-4 py-2.5 text-right">Horas</th>
                    <th class="px-4 py-2.5 text-right">Bandejas</th>
                    <th class="px-4 py-2.5 text-right">Energia</th>
                    <th class="px-4 py-2.5 text-right">Depreciação</th>
                    <th class="px-4 py-2.5 text-right">Manutenção</th>
                    <th class="px-4 py-2.5 text-right">Custo Total</th>
                    <th class="px-4 py-2.5 text-right">Ocupação</th>
                </tr>
            </thead>
            <tbody>${rows}</tbody>
        </table>
    `;
}

function renderReportMaterialsTable(materials) {
    const container = document.getElementById('rep-tab-content-materials');
    if (!container) return;

    if (!materials || materials.length === 0) {
        container.innerHTML = `
            <div class="p-8 text-center text-slate-500 text-xs">
                <i data-lucide="cylinder" class="w-8 h-8 mx-auto mb-2 opacity-40"></i>
                Nenhum filamento consumido no período selecionado.
            </div>
        `;
        return;
    }

    const rows = materials.map(m => `
        <tr class="border-b border-slate-800/60 hover:bg-slate-800/30 transition-colors">
            <td class="px-4 py-3 text-xs font-bold text-white whitespace-nowrap">
                <span class="badge-mat-${(m.material || 'pla').toLowerCase()} px-2 py-0.5 rounded text-[10px] font-bold mr-1.5">${escapeHtml(m.material)}</span>
                ${escapeHtml(m.filament_name)}
            </td>
            <td class="px-4 py-3 text-xs text-slate-400 whitespace-nowrap">${escapeHtml(m.brand || '-')}</td>
            <td class="px-4 py-3 text-xs text-slate-300 whitespace-nowrap">
                <div class="flex items-center gap-1.5">
                    <span class="w-3 h-3 rounded-full border border-slate-600 shrink-0" style="background-color: ${m.color_hex || '#10b981'}"></span>
                    <span>${escapeHtml(m.color || 'Padrão')}</span>
                </div>
            </td>
            <td class="px-4 py-3 text-xs font-mono text-purple-300 font-bold text-right whitespace-nowrap">${m.weight_g.toFixed(0)} g</td>
            <td class="px-4 py-3 text-xs font-mono text-slate-300 text-right whitespace-nowrap">${m.weight_kg.toFixed(3)} kg</td>
            <td class="px-4 py-3 text-xs font-mono text-slate-300 text-right whitespace-nowrap">${m.spools_consumed.toFixed(2)} un</td>
            <td class="px-4 py-3 text-xs font-mono text-emerald-400 font-bold text-right whitespace-nowrap">${formatCurrency(m.cost)}</td>
            <td class="px-4 py-3 text-xs font-mono text-blue-400 text-right whitespace-nowrap">${m.percentage.toFixed(1)}%</td>
        </tr>
    `).join('');

    container.innerHTML = `
        <table class="w-full text-left border-collapse">
            <thead>
                <tr class="border-b border-slate-800 text-[11px] font-bold text-slate-400 uppercase tracking-wider bg-slate-900/50">
                    <th class="px-4 py-2.5">Filamento / Material</th>
                    <th class="px-4 py-2.5">Marca</th>
                    <th class="px-4 py-2.5">Cor</th>
                    <th class="px-4 py-2.5 text-right">Consumo (g)</th>
                    <th class="px-4 py-2.5 text-right">Consumo (kg)</th>
                    <th class="px-4 py-2.5 text-right">Carretéis (1kg)</th>
                    <th class="px-4 py-2.5 text-right">Custo Total</th>
                    <th class="px-4 py-2.5 text-right">Fração (%)</th>
                </tr>
            </thead>
            <tbody>${rows}</tbody>
        </table>
    `;
}

function renderReportFailuresTable(reasons) {
    const container = document.getElementById('rep-tab-content-failures');
    if (!container) return;

    if (!reasons || reasons.length === 0) {
        container.innerHTML = `
            <div class="p-8 text-center text-slate-500 text-xs">
                <i data-lucide="check-circle" class="w-8 h-8 mx-auto mb-2 text-emerald-500 opacity-60"></i>
                Nenhum log de falha ou refugo registrado no período.
            </div>
        `;
        return;
    }

    const rows = reasons.map(r => `
        <tr class="border-b border-slate-800/60 hover:bg-slate-800/30 transition-colors">
            <td class="px-4 py-3 text-xs font-bold text-white whitespace-nowrap">
                <i data-lucide="alert-circle" class="w-3.5 h-3.5 text-rose-400 inline-block mr-1"></i>
                ${escapeHtml(r.reason_label)}
            </td>
            <td class="px-4 py-3 text-xs font-mono text-slate-300 text-right whitespace-nowrap">${r.count}</td>
            <td class="px-4 py-3 text-xs font-mono text-yellow-300 text-right whitespace-nowrap">${r.lost_time_hours.toFixed(1)} h</td>
            <td class="px-4 py-3 text-xs font-mono text-purple-300 text-right whitespace-nowrap">${r.lost_weight_g.toFixed(0)} g</td>
            <td class="px-4 py-3 text-xs font-mono text-rose-400 font-bold text-right whitespace-nowrap">${formatCurrency(r.total_cost)}</td>
            <td class="px-4 py-3 text-xs font-mono text-slate-400 text-right whitespace-nowrap">${r.percentage.toFixed(1)}%</td>
        </tr>
    `).join('');

    container.innerHTML = `
        <table class="w-full text-left border-collapse">
            <thead>
                <tr class="border-b border-slate-800 text-[11px] font-bold text-slate-400 uppercase tracking-wider bg-slate-900/50">
                    <th class="px-4 py-2.5">Causa da Falha</th>
                    <th class="px-4 py-2.5 text-right">Ocorrências</th>
                    <th class="px-4 py-2.5 text-right">Horas Perdidas</th>
                    <th class="px-4 py-2.5 text-right">Material Perdido</th>
                    <th class="px-4 py-2.5 text-right">Prejuízo (R$)</th>
                    <th class="px-4 py-2.5 text-right">Impacto (%)</th>
                </tr>
            </thead>
            <tbody>${rows}</tbody>
        </table>
    `;
}

async function exportReportsCsv() {
    try {
        const params = {
            report_type: 'projects',
            start_date: state.reportFilter.startDate || '',
            end_date: state.reportFilter.endDate || '',
            date_field: state.reportFilter.dateField || 'created_at',
        };
        await API.reports.downloadCsv(params);
        showToast("Relatório exportado com sucesso!", "success");
    } catch (e) {
        showToast("Erro ao exportar relatório CSV.", "error");
    }
}

async function exportCurrentReportTabCsv() {
    try {
        const tab = state.reportFilter.activeTab || 'projects';
        const typeMap = {
            'projects': 'projects',
            'printers': 'machines',
            'materials': 'materials',
            'failures': 'failures'
        };
        const params = {
            report_type: typeMap[tab] || 'projects',
            start_date: state.reportFilter.startDate || '',
            end_date: state.reportFilter.endDate || '',
            date_field: state.reportFilter.dateField || 'created_at',
        };
        await API.reports.downloadCsv(params);
        showToast("Tabela exportada com sucesso!", "success");
    } catch (e) {
        showToast("Erro ao exportar tabela CSV.", "error");
    }
}

window.addEventListener('DOMContentLoaded', async () => {
    initSidebarState();
    refreshIcons();
    setupDropzone();
    setupSummaryPanelStickyHeight();
    initSmoothScroll();

    const sidebar = typeof document.querySelector === 'function' ? document.getElementById('app-sidebar') : null;
    if (sidebar && typeof sidebar.addEventListener === 'function') {
        sidebar.addEventListener('transitionend', (e) => {
            if (e.propertyName === 'width' && typeof updateSummaryPanelHeight === 'function') {
                updateSummaryPanelHeight();
            }
        });
    }

    // Issue #27: Dynamic phone masking for commercial phones and WhatsApp
    attachPhoneMask(document.getElementById('proj-client-phone'));
    attachPhoneMask(document.getElementById('pref-phone'));

    // Issue #19: Close filament/printer/failure/batch modals and dropdowns with ESC key (WAI-ARIA dialog pattern)
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' || e.key === 'Esc') {
            closeFilamentModal();
            closePrinterModal();
            closeFailureModal();
            closePlateBatchModal();
            closeAllFilamentDropdowns();
        }
    });

    // Close filament custom dropdown when clicking outside
    document.addEventListener('click', (e) => {
        if (!e.target.closest('.filament-dropdown-container')) {
            closeAllFilamentDropdowns();
        }
    });

    // Issue #19: Close modals when clicking on their backdrop (the outer container)
    document.getElementById('modal-filament')?.addEventListener('click', (e) => {
        if (e.target === e.currentTarget) closeFilamentModal();
    });
    document.getElementById('modal-printer')?.addEventListener('click', (e) => {
        if (e.target === e.currentTarget) closePrinterModal();
    });
    document.getElementById('modal-failure')?.addEventListener('click', (e) => {
        if (e.target === e.currentTarget) closeFailureModal();
    });
    document.getElementById('modal-plate-batch')?.addEventListener('click', (e) => {
        if (e.target === e.currentTarget) closePlateBatchModal();
    });

    window.addEventListener('auth:unauthorized', () => {
        document.getElementById('auth-modal').classList.remove('hidden');
    });

    window.addEventListener('auth:logout', () => {
        state.user = null;
        if (typeof window !== 'undefined' && window.location && typeof window.location.hash === 'string') {
            window.location.hash = '#/dashboard';
        }
        document.getElementById('auth-modal').classList.remove('hidden');
    });

    const token = API.getToken();
    if (token) {
        try {
            state.user = await API.auth.getMe();
            document.getElementById('auth-modal').classList.add('hidden');
            updateUserUI();
            await loadAllData();
            const route = getRouteFromHash();
            await applyRoute(route);
        } catch (err) {
            API.clearSession();
            document.getElementById('auth-modal').classList.remove('hidden');
        }
    } else {
        document.getElementById('auth-modal').classList.remove('hidden');
    }
});
