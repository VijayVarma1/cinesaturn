
import { useState } from "react";
import {
    Clapperboard,
    Film,
    Sparkles,
    Clock,
    MonitorPlay,
    WandSparkles,
} from "lucide-react";

export default function AIDirector() {
    const [title, setTitle] = useState("");
    const [concept, setConcept] = useState("");
    const [genre, setGenre] = useState("Adventure");
    const [duration, setDuration] = useState("10 minutes");
    const [style, setStyle] = useState("Cinematic realism");

    function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
        event.preventDefault();
        alert("Your film concept is ready for the screenplay generation stage.");
    }

    return (
        <div className="ai-director">
            <div className="ai-director-header">
                <div>
                    <div className="ai-eyebrow">
                        <Sparkles size={15} /> AI POWERED FILM DEVELOPMENT
                    </div>
                    <h1>AI Director</h1>
                    <p>Turn your imagination into a cinematic production plan.</p>
                </div>
                <div className="ai-director-icon">
                    <Clapperboard size={36} />
                </div>
            </div>

            <div className="ai-workspace-grid">
                <section className="ai-form-panel">
                    <div className="ai-panel-heading">
                        <WandSparkles size={19} />
                        <h2>Start with your idea</h2>
                    </div>
                    <p className="ai-panel-description">
                        Describe your film. Your AI Director will help develop it.
                    </p>

                    <form onSubmit={handleSubmit}>
                        <label>Film title</label>
                        <input
                            value={title}
                            onChange={(e) => setTitle(e.target.value)}
                            placeholder="Give your film a working title"
                            required
                        />

                        <label>Story concept</label>
                        <textarea
                            value={concept}
                            onChange={(e) => setConcept(e.target.value)}
                            placeholder="Describe your story, characters, setting and the events you imagine..."
                            rows={7}
                            required
                        />

                        <div className="ai-form-row">
                            <div>
                                <label>Genre</label>
                                <select value={genre} onChange={(e) => setGenre(e.target.value)}>
                                    {[
                                        "Adventure", "Action", "Thriller", "Mystery", "Horror",
                                        "Drama", "Comedy", "Romance", "Historical", "Fantasy",
                                        "Science Fiction", "Documentary", "Animation", "Other"
                                    ].map((item) => (
                                        <option key={item}>{item}</option>
                                    ))}
                                </select>
                            </div>

                            <div>
                                <label>Film duration</label>
                                <select value={duration} onChange={(e) => setDuration(e.target.value)}>
                                    {["1 minute", "5 minutes", "10 minutes", "20 minutes",
                                        "30 minutes", "60 minutes", "90 minutes", "120 minutes"
                                    ].map((item) => (
                                        <option key={item}>{item}</option>
                                    ))}
                                </select>
                            </div>
                        </div>

                        <label>Visual direction</label>
                        <select value={style} onChange={(e) => setStyle(e.target.value)}>
                            {[
                                "Cinematic realism",
                                "Hollywood blockbuster",
                                "Dark and atmospheric",
                                "Documentary style",
                                "Fantasy and surreal",
                                "Anime",
                                "Vintage cinema"
                            ].map((item) => (
                                <option key={item}>{item}</option>
                            ))}
                        </select>

                        <button className="ai-generate-button" type="submit">
                            <Sparkles size={17} />
                            Develop my film
                        </button>
                    </form>
                </section>

                <aside className="ai-output-panel">
                    <div className="ai-output-icon">
                        <Film size={32} />
                    </div>
                    <h2>Your film starts here</h2>
                    <p>
                        Your creative brief will become the foundation for a complete
                        screenplay, scene breakdown and cinematic shot plan.
                    </p>

                    <div className="ai-stage-list">
                        <div><span>01</span><div><strong>Story development</strong><small>Plot, characters and narrative</small></div></div>
                        <div><span>02</span><div><strong>Screenplay</strong><small>Scenes, action and dialogue</small></div></div>
                        <div><span>03</span><div><strong>Shot planning</strong><small>Camera, lighting and composition</small></div></div>
                        <div><span>04</span><div><strong>Storyboard</strong><small>Visualise every scene</small></div></div>
                    </div>

                    <div className="ai-note">
                        <Clock size={16} />
                        <span>Creative control stays in your hands.</span>
                    </div>
                </aside>
            </div>
        </div>
    );
}
