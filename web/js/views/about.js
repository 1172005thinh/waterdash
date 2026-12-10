import { icon } from "../icons.js";
import { t } from "../i18n.js";
import { escapeHtml } from "../ui.js";

const PROFESSOR = {
  name: "Dr. Nguyen Quang Hung",
  email: "nghung@hcmut.edu.vn",
  university: "HCMUT - VNU",
  universityUrl: "https://hcmut.edu.vn/",
};

const TEAM_MEMBERS = [
  { name: "Do Dang Khoa", initials: "DK", url: "https://github.com/KhoaDo259" },
  { name: "Le Hoang Tan", initials: "HT", url: "https://github.com/TanLee24" },
  { name: "Nguyen Hung Thinh", initials: "HT", url: "https://github.com/1172005thinh" },
  { name: "Do Manh Tat", initials: "MT", url: "https://github.com/MT-024" },
];

const RAW_LICENSE_URL =
  "https://raw.githubusercontent.com/1172005thinh/waterdash/main/LICENSE.md";
const REPO_URL = "https://github.com/1172005thinh/waterdash.git";

function shortHandle(url) {
  return url.replace(/^https?:\/\/github\.com\//i, "@");
}

function renderAbout(container) {
  container.innerHTML = `
    <div class="about-shell">
      <section class="glass about-hero">
        <div class="about-hero-head">
          <div class="about-hero-title">
            <span class="about-hero-mark" aria-hidden="true">${icon("droplet", 22)}</span>
            <div>
              <h1>${escapeHtml(t("about.title"))}</h1>
              <span class="pill mono about-course-tag">HCMUT-CO3141-261-9</span>
            </div>
          </div>
          <a class="btn btn-sm" href="#/overview">
            ${icon("arrowLeft", 15)}
            <span>${escapeHtml(t("nav.overview"))}</span>
          </a>
        </div>
        <p class="about-desc">${escapeHtml(t("about.description"))}</p>
      </section>

      <div class="about-grid">
        <section class="glass card">
          <div class="card-header">
            <h2 class="card-title">
              ${icon("graduationCap", 18)}
              <span>${escapeHtml(t("about.supervisor"))}</span>
            </h2>
          </div>
          <div class="about-meta-list">
            <div class="about-person-card">
              <span class="about-avatar" aria-hidden="true">QH</span>
              <div class="about-person-info">
                <strong class="about-person-name">${escapeHtml(PROFESSOR.name)}</strong>
                <a class="about-contact-pill mono" href="mailto:${escapeHtml(PROFESSOR.email)}">
                  ${icon("mail", 14)}
                  <span>${escapeHtml(PROFESSOR.email)}</span>
                </a>
              </div>
            </div>
            <a
              id="about-university-link"
              class="about-university-card"
              href="${escapeHtml(PROFESSOR.universityUrl)}"
              target="_blank"
              rel="noopener noreferrer"
            >
              <span class="about-avatar about-avatar--logo" aria-hidden="true">
                <img src="assets/hcmut-logo.png" alt="" width="28" height="28" />
              </span>
              <span class="about-person-info">
                <strong class="about-person-name">${escapeHtml(PROFESSOR.university)}</strong>
                <span class="about-member-handle mono">hcmut.edu.vn</span>
              </span>
              <span class="about-member-ext" aria-hidden="true">${icon("externalLink", 14)}</span>
            </a>
          </div>
        </section>

        <section class="glass card">
          <div class="card-header">
            <h2 class="card-title">
              ${icon("fileText", 18)}
              <span>${escapeHtml(t("about.licenseTitle"))} &amp; ${escapeHtml(t("about.repoTitle"))}</span>
            </h2>
          </div>
          <div class="about-meta-list">
            <div class="about-meta-row">
              <span class="about-meta-val">${escapeHtml(t("about.licenseValue"))}</span>
              <a
                id="about-license-link"
                class="btn btn-sm"
                href="${RAW_LICENSE_URL}"
                target="_blank"
                rel="noopener noreferrer"
              >
                ${icon("fileText", 14)}
                <span>${escapeHtml(t("about.viewLicense"))}</span>
                ${icon("externalLink", 13)}
              </a>
            </div>
            <div class="about-meta-row">
              <span class="about-meta-label">
                ${icon("gitBranch", 15)}
                <span class="mono">1172005thinh/waterdash</span>
              </span>
              <a
                id="about-repo-link"
                class="btn btn-sm btn-primary"
                href="${REPO_URL}"
                target="_blank"
                rel="noopener noreferrer"
              >
                <span>${escapeHtml(t("about.openRepo"))}</span>
                ${icon("externalLink", 13)}
              </a>
            </div>
          </div>
        </section>
      </div>

      <section class="glass card">
        <div class="card-header">
          <h2 class="card-title">
            ${icon("users", 18)}
            <span>${escapeHtml(t("about.team"))}</span>
          </h2>
          <span class="pill mono">${TEAM_MEMBERS.length}</span>
        </div>
        <div class="about-team-grid">
          ${TEAM_MEMBERS.map(
            (m) => `
              <a
                class="about-member-card"
                href="${escapeHtml(m.url)}"
                target="_blank"
                rel="noopener noreferrer"
              >
                <span class="about-avatar" aria-hidden="true">${escapeHtml(m.initials)}</span>
                <span class="about-person-info">
                  <strong class="about-person-name">${escapeHtml(m.name)}</strong>
                  <span class="about-member-handle mono">${escapeHtml(shortHandle(m.url))}</span>
                </span>
                <span class="about-member-ext" aria-hidden="true">${icon("externalLink", 14)}</span>
              </a>
            `
          ).join("")}
        </div>
      </section>
    </div>
  `;
}

export async function mountAbout(container, ctx) {
  renderAbout(container);
  return {
    onThemeOrLang() {
      if (!ctx.disposed) renderAbout(container);
    },
    dispose() {},
  };
}
