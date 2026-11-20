
import { useEffect, useState } from "react";

import {
  Clapperboard,
  LayoutDashboard,
  Film,
  WandSparkles,
  Images,
  Settings,
  Plus,
  Search,
  Bell,
  Play,
  Clock3,
  FolderOpen,
  ArrowUpRight,
  Sparkles,
  MoreHorizontal,
  Video,
  AudioLines,
  X,
  LoaderCircle,
  RefreshCw,
} from "lucide-react";

import "./App.css";
import AIDirector from "./AIDirector";

const API_URL = "http://localhost:8000";

type Project = {
  id: number;
  title: string;
  genre: string;
  description: string;
  status: string;
  created_at: string;
};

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
  const [activePage, setActivePage] = useState<
      "dashboard" | "ai-director"
  >("dashboard");
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [selectedProject, setSelectedProject] = useState<Project | null>(null);

  const [title, setTitle] = useState("");
  const [genre, setGenre] = useState("Short Film");
  const [description, setDescription] = useState("");

  async function loadProjects() {
    setLoading(true);
    setError("");

    try {
      const response = await fetch(`${API_URL}/api/projects`);

      if (!response.ok) {
        throw new Error(`Server returned ${response.status}`);
      }

      const data: Project[] = await response.json();
      setProjects(data);
    } catch (err) {
      console.error("Unable to load projects:", err);
      setError(
          "Could not connect to CineForge backend. Make sure the FastAPI server is running on port 8000."
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadProjects();
  }, []);

  async function handleCreateProject(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!title.trim()) return;

    setSaving(true);
    setError("");

    try {
      const response = await fetch(`${API_URL}/api/projects`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          title: title.trim(),
          genre,
          description: description.trim(),
        }),
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || "Unable to create project");
      }

      setTitle("");
      setGenre("Short Film");
      setDescription("");
      setShowCreateModal(false);

      await loadProjects();
    } catch (err) {
      console.error("Project creation failed:", err);
      setError(
          err instanceof Error ? err.message : "Unable to create project."
      );
    } finally {
      setSaving(false);
    }
  }

  function openCreateModal() {
    setError("");
    setShowCreateModal(true);
  }

  return (
      <div className="studio">
        <aside className="sidebar">
          <div className="brand">
            <div className="brand-icon">
              <Clapperboard size={23} />
            </div>
            <div>
              <h2>CineForge</h2>
              <span>AI FILM STUDIO</span>
            </div>
          </div>

          <div className="workspace-label">WORKSPACE</div>


          <nav>
            <a
                className={`nav-item ${activePage === "dashboard" ? "active" : ""}`}
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setActivePage("dashboard");
                }}
            >
              <LayoutDashboard size={18} /> Dashboard
            </a>

            <a className="nav-item" href="#" onClick={(e) => e.preventDefault()}>
              <Film size={18} /> My Projects
            </a>

            <a
                className={`nav-item ${activePage === "ai-director" ? "active" : ""}`}
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setActivePage("ai-director");
                }}
            >
              <WandSparkles size={18} /> AI Director
              <span className="new-tag">AI</span>
            </a>

            <a className="nav-item" href="#" onClick={(e) => e.preventDefault()}>
              <Images size={18} /> Storyboards
            </a>

            <a className="nav-item" href="#" onClick={(e) => e.preventDefault()}>
              <FolderOpen size={18} /> Asset Library
            </a>
          </nav>


          <div className="sidebar-bottom">
            <div className="storage-card">
              <div className="storage-title">
                <span>Studio storage</span>
                <span>0%</span>
              </div>
              <div className="storage-bar">
                <div />
              </div>
              <small>Local storage will be configured later.</small>
            </div>

            <a className="nav-item">
              <Settings size={18} /> Settings
            </a>

            <div className="profile">
              <div className="avatar">CF</div>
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
              <strong>
                {activePage === "ai-director" ? "AI Director" : "Dashboard"}
              </strong>
            </div>

            <div className="top-actions">
              <button className="icon-button" aria-label="Search">
                <Search size={19} />
              </button>
              <button className="icon-button" aria-label="Notifications">
                <Bell size={19} />
              </button>
              <div className="avatar small-avatar">CF</div>
            </div>
          </header>

          {activePage === "ai-director" ? (
              <AIDirector />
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

              <button className="primary-button" onClick={openCreateModal}>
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
                <button className="hero-button" onClick={openCreateModal}>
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
                <p>Your creative activity at a glance.</p>
              </div>
            </div>

            <div className="stats-grid">
              <div className="stat-card">
                <div className="stat-icon purple-icon">
                  <Film />
                </div>
                <span>Total projects</span>
                <h3>{loading ? "..." : String(projects.length).padStart(2, "0")}</h3>
                <small>Across your workspace</small>
              </div>

              <div className="stat-card">
                <div className="stat-icon blue-icon">
                  <Video />
                </div>
                <span>Scenes created</span>
                <h3>00</h3>
                <small>Ready for production</small>
              </div>

              <div className="stat-card">
                <div className="stat-icon orange-icon">
                  <Clock3 />
                </div>
                <span>Production time</span>
                <h3>00h</h3>
                <small>Time invested</small>
              </div>

              <div className="stat-card">
                <div className="stat-icon green-icon">
                  <Sparkles />
                </div>
                <span>AI generations</span>
                <h3>00</h3>
                <small>Images and video clips</small>
              </div>
            </div>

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
                  <button className="primary-button" onClick={openCreateModal}>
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
                            <span>CREATIVE PROJECT</span>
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
                            <strong>0%</strong>
                          </div>

                          <div className="progress-track">
                            <div style={{ width: "0%" }} />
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
              <span>CineForge AI Studio · Version 0.2.0</span>
              <span>Craft your vision.</span>
            </footer>
          </section>
          )}
        </main>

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
                    <option>Short Film</option>
                    <option>Feature Film</option>
                    <option>Cinematic Trailer</option>
                    <option>Science Fiction</option>
                    <option>Fantasy</option>
                    <option>Documentary</option>
                    <option>Advertisement</option>
                    <option>Music Video</option>
                    <option>Other</option>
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
                    setSelectedProject(null);
                  }
                }}
            >
              <div className="cf-modal">
                <div className="cf-modal-header">
                  <div>
                    <span className="eyebrow">PROJECT DETAILS</span>
                    <h2>{selectedProject.title}</h2>
                    <p>{selectedProject.genre}</p>
                  </div>
                  <button
                      className="cf-close-button"
                      onClick={() => setSelectedProject(null)}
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
                    <strong>Status</strong>
                    <span>{selectedProject.status}</span>
                  </div>
                  <div>
                    <strong>Created</strong>
                    <span>{new Date(selectedProject.created_at).toLocaleString()}</span>
                  </div>
                </div>

                <div className="cf-form-actions">
                  <button
                      className="cf-cancel-button"
                      onClick={() => setSelectedProject(null)}
                  >
                    Close
                  </button>
                  <button
                      className="primary-button"
                      onClick={() => setSelectedProject(null)}
                  >
                    Continue <ArrowUpRight size={16} />
                  </button>
                </div>
              </div>
            </div>
        )}
      </div>
  );
}

export default App;
