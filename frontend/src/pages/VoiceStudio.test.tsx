import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { voiceApi } from "../api/voice";
import type { VoiceProfileDetail, VoiceProfileSummary, VoiceRuntimeStatus } from "../api/voice";
import VoiceStudio from "./VoiceStudio";

vi.mock("../api/voice", () => ({
  voiceApi: {
    status: vi.fn(), profiles: vi.fn(), profile: vi.fn(), createProfile: vi.fn(), addConsent: vi.fn(), prepareReference: vi.fn(),
    trainerScripts: vi.fn(), library: vi.fn(), previewSegments: vi.fn(), generate: vi.fn(), generation: vi.fn(),
    recordingUrl: () => "", referenceUrl: () => "", audioUrl: () => "", segmentUrl: () => "",
  },
}));
const api = vi.mocked(voiceApi);

const status = (over: Partial<VoiceRuntimeStatus> = {}): VoiceRuntimeStatus => ({
  runtime_dir: "D:\\cf\\ai-engine\\voice", installed: true, worker: { running: false }, data_dir: "D:\\cf\\data\\voice_studio",
  data_on_system_drive: false, runtime_on_system_drive: false, limits: {}, transcription: false, ffmpeg: true, settings: {},
  engines: [{ id: "maya2-native", label: "Maya 2 Native", environment: true, models_missing: [], installed: true, revisions: {},
    cpu: false, test_only: false, languages: { en: "supported", hi: "supported", gu: "experimental", ta: "untested" }, measured: {} }],
  languages: {
    en: { name: "English", status: "supported", engines: { "maya2-native": "supported" }, default_engine: "maya2-native" },
    gu: { name: "Gujarati", status: "experimental", engines: { "maya2-native": "experimental" }, default_engine: "maya2-native" },
  },
  ...over,
});

const summary = (over: Partial<VoiceProfileSummary> = {}): VoiceProfileSummary => ({
  id: 1, name: "My voice", speaker_name: "Alex Example", description: "", default_language: "en", status: "draft", version: 2,
  folder: "Profiles/Profile_1", created_at: "", updated_at: "", last_backup_at: null, consent: null,
  coverage: { en: { recordings: 1, usable: 1, seconds: 6, reference: null } }, engines: {}, ...over,
});

const detail = (over: Partial<VoiceProfileDetail> = {}): VoiceProfileDetail => ({
  ...summary(), recordings: [{ id: 3, name: "take.wav", language: "en", style: "neutral", transcript: "Hello there.",
    transcript_source: "user", source: "upload", prompt_id: null, seconds: 6, sample_rate: 48000, channels: 1, status: "ok",
    sha256: "x", created_at: "", checks: { measures: { rms_dbfs: -20 }, reasons: [], reference_ready: true } }],
  consents: [], references: [], generated: 0,
  trainer: { languages: {}, recorded_prompt_ids: [] }, ...over,
});

beforeEach(() => {
  vi.resetAllMocks();
  api.status.mockResolvedValue(status());
  api.profiles.mockResolvedValue([summary()]);
  api.profile.mockResolvedValue(detail());
  api.library.mockResolvedValue([]);
  api.trainerScripts.mockResolvedValue({ categories: [{ id: "warmup", label: "Warm-up", style: "neutral" }],
    prompts: [{ id: "en-warmup-1", category: "warmup", language: "en", text: "Good morning.", style: "neutral" }], targets: {} });
});

describe("Voice Studio", () => {
  it("shows the six screens and the profile list", async () => {
    render(<VoiceStudio projects={[]} />);
    expect(await screen.findByText("My voice")).toBeInTheDocument();
    for (const t of ["Voice Profiles", "Quick Voice Clone", "Guided Voice Trainer", "Text-to-Voice", "Audio Library", "Model & Runtime"]) {
      expect(screen.getByRole("tab", { name: new RegExp(t) })).toBeInTheDocument();
    }
  });

  it("blocks reference preparation until consent is recorded", async () => {
    render(<VoiceStudio projects={[]} />);
    await userEvent.click(await screen.findByText("My voice"));
    expect(await screen.findByText(/Uploading audio does not authorise anything/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Prepare reference/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Record consent/ })).toBeInTheDocument();
  });

  it("sends the consent with its scope and confirmation", async () => {
    api.addConsent.mockResolvedValue({} as never);
    render(<VoiceStudio projects={[]} />);
    await userEvent.click(await screen.findByText("My voice"));
    await userEvent.type(await screen.findByLabelText(/Recorded by/), "Alex Example");
    await userEvent.type(screen.getByLabelText(/Consent statement/), "I agree that my recorded voice may be used for training videos at work.");
    await userEvent.click(screen.getByLabelText(/I confirm Alex Example gave this consent/));
    await userEvent.click(screen.getByRole("button", { name: /Record consent/ }));
    await waitFor(() => expect(api.addConsent).toHaveBeenCalled());
    const body = api.addConsent.mock.calls[0][1] as { confirm: boolean; scope: { languages: string[]; clone: boolean } };
    expect(body.confirm).toBe(true);
    expect(body.scope.languages).toEqual(["en"]);
    expect(body.scope.clone).toBe(true);
  });

  it("offers only languages that passed Cinesaturn's tests and are inside the consent", async () => {
    const ready = summary({ status: "ready", consent: { id: 1, speaker_name: "Alex Example", relationship: "self", recorded_by: "Alex Example",
      statement: "x", method: "typed_attestation", scope: { clone: true, generate: true, languages: ["en", "gu", "ta"], uses: [] },
      granted_at: "", expires_at: null, revoked_at: null, revoked_reason: "", state: "active" } });
    api.profiles.mockResolvedValue([ready]);
    render(<VoiceStudio projects={[]} />);
    await userEvent.click(await screen.findByRole("tab", { name: /Text-to-Voice/ }));
    await userEvent.selectOptions(screen.getByLabelText("Voice"), "1");
    const lang = screen.getByLabelText("Language") as HTMLSelectElement;
    const options = Array.from(lang.options).map((o) => o.value);
    expect(options).toEqual(["en", "gu"]);                    // Tamil is in the consent but untested: not offered
    expect(screen.getByText(/Speed/).parentElement?.textContent).toMatch(/unavailable/);
  });

  it("explains when no voice is ready and when the runtime is missing", async () => {
    api.status.mockResolvedValue(status({ installed: false, languages: {} }));
    render(<VoiceStudio projects={[]} />);
    expect(await screen.findByText(/voice runtime is not installed/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /Text-to-Voice/ }));
    expect(screen.getByText(/No ready voice yet/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /Model & Runtime/ }));
    expect(screen.getByText(/No language has passed/)).toBeInTheDocument();
  });

  it("trainer says it does not train a model", async () => {
    render(<VoiceStudio projects={[]} />);
    await userEvent.click(await screen.findByRole("tab", { name: /Guided Voice Trainer/ }));
    expect(screen.getByText(/does not train or fine-tune a model/)).toBeInTheDocument();
  });

  it("shows an error state when the backend is unreachable", async () => {
    api.profiles.mockRejectedValue(new Error("Could not connect to the Cinesaturn backend."));
    render(<VoiceStudio projects={[]} />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/Could not connect/);
  });
});
