
import { Fragment, useEffect, useState } from "react";

import {
  Clapperboard,
  LayoutDashboard,
  Film,
  WandSparkles,
  Images,
  Settings,
  Plus,
  Search,
  Play,
  Clock3,
  FolderOpen,
  Sparkles,
  MoreHorizontal,
  Video,
  Gauge,
  FileSearch,
  AudioLines,
  X,
  LoaderCircle,
  RefreshCw,
  Layers,
  FileText,
  Mic,
  GraduationCap,
  Palette,
  FileImage,
} from "lucide-react";

import "./App.css";
import "./styles/production.css";
import "./styles/screenplay.css";
import "./styles/storyboard.css";
import "./styles/images.css";
import "./styles/assets.css";
import "./styles/editing.css";
import "./styles/audio.css";
import "./styles/voice.css";
import "./styles/workspace.css";
import AIDirector from "./AIDirector";
import { api, type WorkspaceTarget } from "./api/client";
import GlobalSearch from "./components/GlobalSearch";
import NotificationCenter from "./components/NotificationCenter";
import ActiveJobs from "./components/ActiveJobs";
import StorageManager from "./pages/StorageManager";
import "./styles/storage.css";
import { requestProject } from "./navigation";
import ProjectTabs from "./components/ProjectTabs";
import MyProjects from "./pages/MyProjects";
import ScreenplayStudio from "./pages/ScreenplayStudio";
import SettingsPage from "./pages/Settings";
import StoryboardStudio from "./pages/StoryboardStudio";
import ImageStudio from "./pages/ImageStudio";
import VideoStudio from "./pages/VideoStudio";
import AssetLibrary from "./pages/AssetLibrary";
import EditingStudio from "./pages/EditingStudio";
import AudioStudio from "./pages/AudioStudio";
import VoiceStudio from "./pages/VoiceStudio";
import PosterStudio from "./pages/PosterStudio";
import "./styles/poster.css";
import Production from "./pages/Production";
import LfiWorkspace from "./pages/LfiWorkspace";
import "./styles/lfi.css";
import { StorageCard } from "./components/StudioPanels";
import WorkflowLibrary from "./pages/WorkflowLibrary";
import TutorialPanel from "./tutorial/TutorialPanel";
import "./styles/tutorial.css";
import ThemeStudio from "./theme/ThemeStudio";
import "./styles/theme.css";
import "./styles/glass.css";
import "./styles/about.css";
import AboutMenu from "./components/AboutMenu";
import type { AboutTarget } from "./components/AboutMenu";
import DocViewer from "./components/DocViewer";
import type { DocRequest } from "./components/DocViewer";
import { StorageSetup } from "./components/StorageSetup";
import DashboardMetrics from "./components/DashboardMetrics";
import type { Project, WorkflowSummary } from "./types";

type Page = "dashboard" | "projects" | "workflows" | "ai-director" | "screenplay" | "storyboard" | "images" | "video" | "audio" | "voice" | "editing" | "posters" | "assets" | "production" | "lfi" | "settings" | "storage";

const PAGE_TITLES: Record<Page, string> = {
  dashboard: "Dashboard",
  projects: "My Projects",
  workflows: "Workflow Library",
  "ai-director": "AI Director",
  screenplay: "Screenplay Studio",
  storyboard: "Storyboard Studio",
  images: "Image Studio",
  video: "Video Studio",
  audio: "Audio Studio",
  voice: "Voice Studio",
  production: "Production",
  lfi: "LFI workspace",
  editing: "Editing Studio",
  posters: "Poster & Banner Studio",
  assets: "Asset Library",
  settings: "Settings",
  storage: "Storage Manager",
};

const GENRES = [
  "Short Film",
  "Feature Film",
  "Cinematic Trailer",
  "Science Fiction",
  "Fantasy",
  "Documentary",
  "Advertisement",
  "Music Video",
  "Safety Training",
  "Corporate",
  "Educational",
  "Explainer",
  "Other",
];

const coverColors = ["purple", "blue", "orange"];

function formatUpdated(dateString: string) {
  const date = new Date(dateString);
  const now = new Date();
  const diff = now.getTime() - date.getTime();
  const hours = Math.floor(diff / 3600000);
  const days = Math.floor(diff / 86400000);

  if (diff < 60000) return "Just now";
  if (hours < 1) return "Less than an hour ago";
  if (hours < 24) return `${hours}h ago`;
  if (days === 1) return "Yesterday";
  if (days < 7) return `${days} days ago`;

  return date.toLocaleDateString();
}

function App() {
  const [activePage, setActivePage] = useState<Page>("dashboard");
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [createError, setCreateError] = useState("");
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [selectedProject, setSelectedProject] = useState<Project | null>(null);
  // Global search and notifications open a project (optionally on its Documents tab) or a studio page.
  const [searchOpen, setSearchOpen] = useState(false);
  const [projectTab, setProjectTab] = useState<{ id: number; tab: "documents" } | null>(null);
  const [navSeq, setNavSeq] = useState(0);
  const [refreshKey, setRefreshKey] = useState(0);
  // Help & Tutorial drawer. Opening it never changes activePage, so the current page (and any unsaved edit) stays mounted.
  const [tutorialOpen, setTutorialOpen] = useState(false);
  const [themeOpen, setThemeOpen] = useState(false);
  const [docRequest, setDocRequest] = useState<{ seq: number; req: DocRequest } | null>(null);
  const openAbout = (target: AboutTarget) => setDocRequest((d) => ({ seq: (d?.seq ?? 0) + 1,
    req: target === "credits" ? { kind: "credits" } : { kind: "md", path: target === "readme" ? "README.md" : "docs/ARCHITECTURE.md" } }));

  const [workflows, setWorkflows] = useState<WorkflowSummary[]>([]);
  const [workflowsLoading, setWorkflowsLoading] = useState(true);
  const [workflowsError, setWorkflowsError] = useState("");

  const [title, setTitle] = useState("");
  const [genre, setGenre] = useState("Short Film");
  const [description, setDescription] = useState("");
  const [workflowId, setWorkflowId] = useState("ai_filmmaking");

  const activeWorkflows = workflows.filter((w) => w.status === "active");

  async function loadProjects() {
    setLoading(true);
    setError("");

    try {
      setProjects(await api.listProjects());
    } catch (err) {
      console.error("Unable to load projects:", err);
      setError(err instanceof Error ? err.message : "Unable to load projects.");
    } finally {
      setLoading(false);
    }
  }

  // Closing the project window also forgets a tab requested by search (normal opening starts on the pipeline).
  function closeProject() {
    setSelectedProject(null);
    setProjectTab(null);
  }

  function refreshAll() {
    setRefreshKey((key) => key + 1);
    loadProjects();
  }

  // Open what a search result or notification points at: a project (optionally its Documents tab) or a studio,
  // with that studio's project selected (see navigation.ts). Changing navSeq remounts the page with the selection.
  async function openTarget(target: WorkspaceTarget) {
    setThemeOpen(false);
    if (target.page === "project" || target.page === "project-documents") {
      let project = projects.find((p) => p.id === target.project_id);
      if (!project && target.project_id !== null) {
        try {
          project = (await api.listProjects({ includeArchived: true })).find((p) => p.id === target.project_id);
        } catch {
          project = undefined;
        }
      }
      if (project) {
        setProjectTab(target.page === "project-documents" ? { id: project.id, tab: "documents" } : null);
        setSelectedProject(project);
      }
      return;
    }
    if (!(target.page in PAGE_TITLES)) return;
    requestProject(target.page, target.project_id);
    setSelectedProject(null);
    setActivePage(target.page as Page);
    setNavSeq((n) => n + 1);
  }


  useEffect(() => {
    let cancelled = false;
    const message = (err: unknown, fallback: string) =>
        err instanceof Error ? err.message : fallback;

    api.listProjects()
        .then((data) => { if (!cancelled) setProjects(data); })
        .catch((err) => { if (!cancelled) setError(message(err, "Unable to load projects.")); })
        .finally(() => { if (!cancelled) setLoading(false); });

    api.listWorkflows()
        .then((data) => { if (!cancelled) setWorkflows(data); })
        .catch((err) => { if (!cancelled) setWorkflowsError(message(err, "Unable to load workflows.")); })
        .finally(() => { if (!cancelled) setWorkflowsLoading(false); });

    return () => { cancelled = true; };
  }, []);

  async function handleCreateProject(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!title.trim()) return;

    setSaving(true);
    setCreateError("");

    try {
      const created = await api.createProject({
        title: title.trim(),
        genre,
        description: description.trim(),
        workflow_id: workflowId,
      });

      setTitle("");
      setGenre("Short Film");
      setDescription("");
      setShowCreateModal(false);

      refreshAll();
      setSelectedProject(created);
    } catch (err) {
      console.error("Project creation failed:", err);
      setCreateError(
          err instanceof Error ? err.message : "Unable to create project."
      );
    } finally {
      setSaving(false);
    }
  }

  function openCreateModal(preselectedWorkflowId?: string) {
    setCreateError("");
    const chosen = preselectedWorkflowId ?? "ai_filmmaking";
    setWorkflowId(chosen);
    const workflow = workflows.find((w) => w.id === chosen);
    if (workflow && GENRES.includes(workflow.default_genre)) {
      setGenre(workflow.default_genre);
    }
    setShowCreateModal(true);
  }

  function handleWorkflowChange(id: string) {
    setWorkflowId(id);
    const workflow = workflows.find((w) => w.id === id);
    if (workflow && GENRES.includes(workflow.default_genre)) {
      setGenre(workflow.default_genre);
    }
  }

  return (
      <div className="studio">
        <aside className="sidebar">
          <div className="brand">
            <div className="brand-icon">
              <Clapperboard size={23} />
            </div>
            <div>
              <h2>Cinesaturn</h2>
              <span>AI FILM STUDIO</span>
            </div>
          </div>

          <div className="workspace-label">WORKSPACE</div>


          <nav>
            <a
                className={`nav-item ${activePage === "dashboard" ? "active" : ""}`}
                data-tutorial="nav-dashboard"
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setActivePage("dashboard");
                }}
            >
              <LayoutDashboard size={18} /> Dashboard
            </a>

            <a
                className={`nav-item ${activePage === "projects" ? "active" : ""}`}
                data-tutorial="nav-projects"
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setActivePage("projects");
                }}
            >
              <Film size={18} /> My Projects
            </a>

            <a
                className={`nav-item ${activePage === "workflows" ? "active" : ""}`}
                data-tutorial="nav-workflows"
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setActivePage("workflows");
                }}
            >
              <Layers size={18} /> Workflow Library
            </a>

            <a
                className={`nav-item ${activePage === "ai-director" ? "active" : ""}`}
                data-tutorial="nav-ai-director"
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setActivePage("ai-director");
                }}
            >
              <WandSparkles size={18} /> AI Director
              <span className="new-tag">AI</span>
            </a>

            <a
                className={`nav-item ${activePage === "screenplay" ? "active" : ""}`}
                data-tutorial="nav-screenplay"
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setActivePage("screenplay");
                }}
            >
              <FileText size={18} /> Screenplay Studio
            </a>

            <a
                className={`nav-item ${activePage === "storyboard" ? "active" : ""}`}
                data-tutorial="nav-storyboard"
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setActivePage("storyboard");
                }}
            >
              <Images size={18} /> Storyboards
            </a>

            <a
                className={`nav-item ${activePage === "images" ? "active" : ""}`}
                data-tutorial="nav-images"
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setActivePage("images");
                }}
            >
              <Video size={18} /> Image Studio
            </a>

            <a
                className={`nav-item ${activePage === "video" ? "active" : ""}`}
                data-tutorial="nav-video"
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setActivePage("video");
                }}
            >
              <Clapperboard size={18} /> Video Studio
            </a>

            <a
                className={`nav-item ${activePage === "audio" ? "active" : ""}`}
                data-tutorial="nav-audio"
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setActivePage("audio");
                }}
            >
              <AudioLines size={18} /> Audio Studio
            </a>

            <a
                className={`nav-item ${activePage === "voice" ? "active" : ""}`}
                data-tutorial="nav-voice"
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setActivePage("voice");
                }}
            >
              <Mic size={18} /> Voice Studio
            </a>

            <a
                className={`nav-item ${activePage === "editing" ? "active" : ""}`}
                data-tutorial="nav-editing"
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setActivePage("editing");
                }}
            >
              <Clapperboard size={18} /> Editing Studio
            </a>

            <a
                className={`nav-item ${activePage === "posters" ? "active" : ""}`}
                data-tutorial="nav-posters"
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setActivePage("posters");
                }}
            >
              <FileImage size={18} /> Poster & Banner Studio
            </a>

            <a
                className={`nav-item ${activePage === "assets" ? "active" : ""}`}
                data-tutorial="nav-assets"
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setActivePage("assets");
                }}
            >
              <FolderOpen size={18} /> Asset Library
            </a>

            <a
                className={`nav-item ${activePage === "production" ? "active" : ""}`}
                data-tutorial="nav-production"
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setActivePage("production");
                }}
            >
              <Gauge size={18} /> Production
            </a>

            {projects.some((p) => p.workflow_id === "industrial_safety_lfi") && (
              <a
                  className={`nav-item ${activePage === "lfi" ? "active" : ""}`}
                data-tutorial="nav-lfi"
                  href="#"
                  onClick={(e) => {
                    e.preventDefault();
                    setActivePage("lfi");
                  }}
              >
                <FileSearch size={18} /> LFI workspace
              </a>
            )}
          </nav>


          <div className="sidebar-bottom">
            <StorageCard onOpen={() => { setSelectedProject(null); setActivePage("storage"); }} />

            <a
                className={`nav-item ${activePage === "settings" ? "active" : ""}`}
                data-tutorial="nav-settings"
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setActivePage("settings");
                }}
            >
              <Settings size={18} /> Settings
            </a>

            <div className="profile">
              <div className="avatar" aria-label="Cinesaturn">CS</div>
              <div>
                <strong>Studio Creator</strong>
                <small>Personal workspace</small>
              </div>
            </div>
          </div>
        </aside>

        <main className="main">
          <header className="topbar">
            <div className="breadcrumb">
              Workspace <span>/</span>
              <strong>{PAGE_TITLES[activePage]}</strong>
            </div>

            <div className="top-actions">
              <button
                className={`icon-button theme-button ${themeOpen ? "active" : ""}`}
                aria-label="Theme & Colour Palette Studio"
                aria-expanded={themeOpen}
                title="Theme & Colour Palette Studio"
                data-tutorial="header-theme"
                onClick={() => { setTutorialOpen(false); setThemeOpen((open) => !open); }}
              >
                <Palette size={19} />
              </button>
              <AboutMenu onOpen={openAbout} />
              <button
                className={`tutorial-button ${tutorialOpen ? "active" : ""}`}
                aria-label="Help & Tutorial"
                aria-expanded={tutorialOpen}
                title="Help & Tutorial"
                data-tutorial="header-tutorial"
                onClick={() => { setThemeOpen(false); setTutorialOpen((open) => !open); }}
              >
                <GraduationCap size={18} /> <span>Tutorial</span>
              </button>
              <button className={`icon-button ${searchOpen ? "active" : ""}`} aria-label="Search" title="Search"
                aria-haspopup="dialog" aria-expanded={searchOpen} onClick={() => setSearchOpen(true)}>
                <Search size={19} />
              </button>
              <NotificationCenter onOpen={(t) => void openTarget(t)} />
              <ActiveJobs onOpen={(t) => void openTarget(t)} />
              <div className="avatar small-avatar" aria-label="Cinesaturn">CS</div>
            </div>
          </header>

          <Fragment key={navSeq}>{activePage === "ai-director" ? (
              <AIDirector
                  projects={projects}
                  projectsLoading={loading}
                  projectsError={error}
                  onOpenProject={setSelectedProject}
                  onCreateProject={() => openCreateModal()}
              />
          ) : activePage === "workflows" ? (
              <WorkflowLibrary
                  workflows={workflows}
                  loading={workflowsLoading}
                  error={workflowsError}
                  onStartProject={(id) => openCreateModal(id)}
              />
          ) : activePage === "screenplay" ? (
              <ScreenplayStudio
                  projects={projects}
                  projectsLoading={loading}
                  projectsError={error}
                  onOpenProject={setSelectedProject}
              />
          ) : activePage === "storyboard" ? (
              <StoryboardStudio
                  projects={projects}
                  projectsLoading={loading}
                  projectsError={error}
                  onOpenProject={setSelectedProject}
              />
          ) : activePage === "images" ? (
              <ImageStudio
                  projects={projects}
                  projectsLoading={loading}
                  projectsError={error}
                  onOpenProject={setSelectedProject}
              />
          ) : activePage === "video" ? (
              <VideoStudio
                  projects={projects}
                  projectsLoading={loading}
                  projectsError={error}
                  onOpenProject={setSelectedProject}
              />
          ) : activePage === "lfi" ? (
              <LfiWorkspace projects={projects} projectsLoading={loading} projectsError={error} />
          ) : activePage === "production" ? (
              <Production projects={projects} projectsLoading={loading} projectsError={error}
                  onProjectsChanged={loadProjects} onOpenProject={setSelectedProject} />
          ) : activePage === "audio" ? (
              <AudioStudio projects={projects} projectsLoading={loading} projectsError={error} />
          ) : activePage === "voice" ? (
              <VoiceStudio projects={projects} />
          ) : activePage === "editing" ? (
              <EditingStudio projects={projects} projectsLoading={loading} projectsError={error} />
          ) : activePage === "posters" ? (
              <PosterStudio projects={projects} />
          ) : activePage === "assets" ? (
              <AssetLibrary projects={projects} onOpenImages={() => setActivePage("images")} />
          ) : activePage === "storage" ? (
              <StorageManager onOpenTarget={(t) => void openTarget(t)} />
          ) : activePage === "settings" ? (
              <SettingsPage />
          ) : activePage === "projects" ? (
              <MyProjects
                  workflows={workflows}
                  refreshKey={refreshKey}
                  onOpen={setSelectedProject}
                  onCreate={() => openCreateModal()}
                  onChanged={loadProjects}
              />
          ) : (
              <section className="content">
            <div className="welcome-row">
              <div>
                <div className="eyebrow">
                  <Sparkles size={15} /> YOUR CREATIVE WORKSPACE
                </div>
                <h1>
                  Make something <span>extraordinary.</span>
                </h1>
                <p>Your ideas. Your vision. Powered by AI.</p>
              </div>

              <button className="primary-button" onClick={() => openCreateModal()}>
                <Plus size={18} /> New Project
              </button>
            </div>

            <div className="hero-card">
              <div className="hero-content">
                <div className="hero-badge">
                  <WandSparkles size={14} /> AI FILMMAKING STUDIO
                </div>
                <h2>
                  From imagination
                  <br />
                  to the big screen.
                </h2>
                <p>
                  Transform your ideas into cinematic stories. Create scenes,
                  design characters and bring your imagination to life.
                </p>
                <button className="hero-button" onClick={() => openCreateModal()}>
                  <Plus size={17} /> Start creating
                </button>
              </div>

              <div className="hero-art">
                <div className="orbit orbit-one" />
                <div className="orbit orbit-two" />
                <div className="film-symbol">
                  <Clapperboard size={76} strokeWidth={1.1} />
                  <Sparkles className="film-sparkle" size={25} />
                </div>
                <div className="floating-chip chip-one">
                  <Video size={15} /> AI Video
                </div>
                <div className="floating-chip chip-two">
                  <Images size={15} /> Storyboard
                </div>
                <div className="floating-chip chip-three">
                  <AudioLines size={15} /> Audio
                </div>
              </div>
            </div>

            {error && (
                <div className="cf-alert" role="alert">
                  <span>{error}</span>
                  <button onClick={loadProjects} aria-label="Retry">
                    <RefreshCw size={16} /> Retry
                  </button>
                </div>
            )}

            <div className="section-heading">
              <div>
                <h2>Production overview</h2>
                <p>Counted from your studio - nothing here is estimated.</p>
              </div>
            </div>

            <StorageSetup mode="prompt" />
            <DashboardMetrics refreshKey={refreshKey + projects.length} />

            <div className="section-heading projects-heading">
              <div>
                <h2>Recent projects</h2>
                <p>Continue where your creativity left off.</p>
              </div>
              <button className="text-button" onClick={loadProjects}>
                Refresh <RefreshCw size={15} />
              </button>
            </div>

            {loading ? (
                <div className="cf-empty-state">
                  <LoaderCircle className="cf-spinner" size={25} />
                  <p>Loading your projects...</p>
                </div>
            ) : projects.length === 0 ? (
                <div className="cf-empty-state">
                  <FolderOpen size={32} />
                  <h3>No projects yet</h3>
                  <p>Create your first film project to get started.</p>
                  <button className="primary-button" onClick={() => openCreateModal()}>
                    <Plus size={17} /> Create first project
                  </button>
                </div>
            ) : (
                <div className="projects-grid">
                  {projects.map((project, index) => (
                      <div className="project-card" key={project.id}>
                        <div
                            className={`project-cover ${coverColors[index % coverColors.length]}`}
                        >
                          <div className="cover-icon">
                            <Clapperboard size={36} />
                          </div>
                          <button
                              className="more-button"
                              onClick={() => setSelectedProject(project)}
                              aria-label={`View ${project.title}`}
                          >
                            <MoreHorizontal size={19} />
                          </button>
                          <div className="cover-label">
                            <span>{project.workflow_name.toUpperCase()}</span>
                          </div>
                        </div>

                        <div className="project-info">
                          <div className="project-title">
                            <div>
                              <h3>{project.title}</h3>
                              <span>{project.genre}</span>
                            </div>
                            <span className="status">{project.status}</span>
                          </div>

                          <div className="progress-label">
                            <span>Production progress</span>
                            <strong>{project.progress}%</strong>
                          </div>

                          <div className="progress-track">
                            <div style={{ width: `${project.progress}%` }} />
                          </div>

                          <div className="project-footer">
                      <span>
                        <Clock3 size={14} /> {formatUpdated(project.created_at)}
                      </span>
                            <button onClick={() => setSelectedProject(project)}>
                              <Play size={14} /> Open
                            </button>
                          </div>
                        </div>
                      </div>
                  ))}
                </div>
            )}

            <footer className="footer">
              <span>Cinesaturn · Version {__APP_VERSION__}</span>
              <span>Craft your vision.</span>
            </footer>
          </section>
          )}</Fragment>
        </main>
        {searchOpen && <GlobalSearch onClose={() => setSearchOpen(false)} onOpen={(t) => void openTarget(t)} />}

        {tutorialOpen && (
          <TutorialPanel
            activePage={activePage}
            workflows={workflows}
            projects={projects}
            onClose={() => setTutorialOpen(false)}
            onNavigate={(page) => {
              if (page === "theme") { setTutorialOpen(false); setThemeOpen(true); return; }
              setActivePage(page as Page);
            }}
            onOpenProject={(project) => setSelectedProject(project)}
          />
        )}

        <ThemeStudio open={themeOpen} onClose={() => setThemeOpen(false)} />

        {docRequest && <DocViewer key={docRequest.seq} request={docRequest.req} onClose={() => setDocRequest(null)} />}

        {showCreateModal && (
            <div
                className="cf-modal-backdrop"
                onMouseDown={(event) => {
                  if (event.target === event.currentTarget) {
                    setShowCreateModal(false);
                  }
                }}
            >
              <div className="cf-modal">
                <div className="cf-modal-header">
                  <div>
                <span className="eyebrow">
                  <Sparkles size={14} /> NEW PRODUCTION
                </span>
                    <h2>Create a film project</h2>
                    <p>Start with an idea. Build something extraordinary.</p>
                  </div>
                  <button
                      className="cf-close-button"
                      onClick={() => setShowCreateModal(false)}
                      aria-label="Close"
                  >
                    <X size={20} />
                  </button>
                </div>

                <form onSubmit={handleCreateProject}>
                  <label htmlFor="project-workflow">Production workflow</label>
                  <select
                      id="project-workflow"
                      value={workflowId}
                      onChange={(event) => handleWorkflowChange(event.target.value)}
                      disabled={activeWorkflows.length === 0}
                  >
                    {activeWorkflows.length === 0 && (
                        <option value="ai_filmmaking">AI Filmmaking</option>
                    )}
                    {activeWorkflows.map((workflow) => (
                        <option key={workflow.id} value={workflow.id}>
                          {workflow.name}
                        </option>
                    ))}
                  </select>

                  <label htmlFor="project-title">Project title</label>
                  <input
                      id="project-title"
                      value={title}
                      onChange={(event) => setTitle(event.target.value)}
                      placeholder="e.g. The Last Horizon"
                      maxLength={200}
                      required
                      autoFocus
                  />

                  <label htmlFor="project-genre">Project type / genre</label>
                  <select
                      id="project-genre"
                      value={genre}
                      onChange={(event) => setGenre(event.target.value)}
                  >
                    {GENRES.map((item) => (
                        <option key={item}>{item}</option>
                    ))}
                  </select>

                  <label htmlFor="project-description">Project description</label>
                  <textarea
                      id="project-description"
                      value={description}
                      onChange={(event) => setDescription(event.target.value)}
                      placeholder="Describe your film idea..."
                      rows={4}
                      maxLength={2000}
                  />

                  {createError && (
                      <div className="cf-stage-error" role="alert">{createError}</div>
                  )}

                  <div className="cf-form-actions">
                    <button
                        type="button"
                        className="cf-cancel-button"
                        onClick={() => setShowCreateModal(false)}
                        disabled={saving}
                    >
                      Cancel
                    </button>
                    <button
                        type="submit"
                        className="primary-button"
                        disabled={saving || !title.trim()}
                    >
                      {saving ? (
                          <>
                            <LoaderCircle className="cf-spinner" size={17} />
                            Saving...
                          </>
                      ) : (
                          <>
                            <Plus size={17} /> Create project
                          </>
                      )}
                    </button>
                  </div>
                </form>
              </div>
            </div>
        )}

        {selectedProject && (
            <div
                className="cf-modal-backdrop"
                onMouseDown={(event) => {
                  if (event.target === event.currentTarget) {
                    closeProject();
                  }
                }}
            >
              <div className="cf-modal cf-modal-wide">
                <div className="cf-modal-header">
                  <div>
                    <span className="eyebrow">PROJECT DETAILS</span>
                    <h2>{selectedProject.title}</h2>
                    <p>{selectedProject.genre}</p>
                  </div>
                  <button
                      className="cf-close-button"
                      onClick={() => closeProject()}
                      aria-label="Close"
                  >
                    <X size={20} />
                  </button>
                </div>

                <div className="cf-project-details">
                  <p>{selectedProject.description || "No description added yet."}</p>
                  <div>
                    <strong>Project ID</strong>
                    <span>#{selectedProject.id}</span>
                  </div>
                  <div>
                    <strong>Workflow</strong>
                    <span>{selectedProject.workflow_name}</span>
                  </div>
                  <div>
                    <strong>Status</strong>
                    <span>
                      {selectedProject.status}
                      {selectedProject.archived_at ? " · Archived" : ""}
                    </span>
                  </div>
                  <div>
                    <strong>Created</strong>
                    <span>{new Date(selectedProject.created_at).toLocaleString()}</span>
                  </div>
                </div>

                <ProjectTabs
                    key={`${selectedProject.id}-${projectTab?.id === selectedProject.id ? projectTab.tab : "default"}`}
                    initialTab={projectTab?.id === selectedProject.id ? projectTab.tab : undefined}
                    project={selectedProject}
                    workflow={workflows.find((w) => w.id === selectedProject.workflow_id)}
                    onChange={refreshAll}
                />

                <div className="cf-form-actions">
                  <button
                      className="cf-cancel-button"
                      onClick={() => closeProject()}
                  >
                    Close
                  </button>
                </div>
              </div>
            </div>
        )}
      </div>
  );
}

export default App;
