"use client";

import type { ReactNode } from "react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Room } from "livekit-client";

type Stage = "loading" | "intro" | "preflight" | "interview" | "disconnected" | "completed" | "error";

type PublicConfig = {
  valid: boolean;
  expires_at: string;
  attempts_remaining: number;
  notice_version: string;
  requires_microphone: boolean;
  requires_audio_output: boolean;
  audio_recording_enabled: boolean;
};

type StartResponse = {
  session_id: string;
  status: "ready" | "in_progress" | "disconnected" | "completed" | "failed";
  room_name: string;
  server_url: string;
  participant_token: string;
  expires_in_seconds: number;
  resume_token: string;
};

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api";

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { "content-type": "application/json", ...init?.headers },
  });
  if (!response.ok) {
    throw new Error(response.status === 410 ? "Este acesso expirou." : "Não foi possível continuar agora.");
  }
  return response.json() as Promise<T>;
}

export function CandidateInterview({ inviteToken }: { inviteToken: string }) {
  const [stage, setStage] = useState<Stage>("loading");
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [accepted, setAccepted] = useState(false);
  const [microphoneReady, setMicrophoneReady] = useState(false);
  const [audioReady, setAudioReady] = useState(false);
  const [audioPlayed, setAudioPlayed] = useState(false);
  const [checkingAudio, setCheckingAudio] = useState(false);
  const [session, setSession] = useState<StartResponse | null>(null);
  const [message, setMessage] = useState("");
  const [elapsed, setElapsed] = useState(0);
  const roomRef = useRef<Room | null>(null);
  const remoteAudioElementsRef = useRef<HTMLMediaElement[]>([]);
  const storageKey = useMemo(() => `ia-rh:resume:${inviteToken}`, [inviteToken]);

  const connectVoice = useCallback(async (access: StartResponse) => {
    const { Room: LiveKitRoom, RoomEvent } = await import("livekit-client");
    const removeRemoteAudio = () => {
      remoteAudioElementsRef.current.forEach((element) => element.remove());
      remoteAudioElementsRef.current = [];
    };
    const previousRoom = roomRef.current;
    roomRef.current = null;
    previousRoom?.disconnect();
    removeRemoteAudio();

    const room = new LiveKitRoom({ adaptiveStream: true, dynacast: true });
    roomRef.current = room;
    room.on(RoomEvent.TrackSubscribed, (track) => {
      if (track.kind !== "audio") return;
      const element = track.attach();
      element.autoplay = true;
      element.dataset.iaRhRemoteAudio = "true";
      element.style.display = "none";
      document.body.appendChild(element);
      remoteAudioElementsRef.current.push(element);
    });
    room.on(RoomEvent.TrackUnsubscribed, (track) => {
      const detached = track.detach();
      detached.forEach((element) => element.remove());
      remoteAudioElementsRef.current = remoteAudioElementsRef.current.filter(
        (element) => !detached.includes(element),
      );
    });
    room.on(RoomEvent.Disconnected, () => {
      if (roomRef.current === room) {
        roomRef.current = null;
        removeRemoteAudio();
        setStage("disconnected");
      }
    });

    try {
      await room.connect(access.server_url, access.participant_token, { autoSubscribe: true });
      await room.startAudio();
      await room.localParticipant.setMicrophoneEnabled(true);
    } catch (error) {
      if (roomRef.current === room) roomRef.current = null;
      room.disconnect();
      throw error;
    }
  }, []);

  useEffect(() => () => {
    const room = roomRef.current;
    roomRef.current = null;
    room?.disconnect();
    remoteAudioElementsRef.current.forEach((element) => element.remove());
    remoteAudioElementsRef.current = [];
  }, []);

  useEffect(() => {
    api<PublicConfig>(`/v1/public/interviews/${encodeURIComponent(inviteToken)}/config`)
      .then((result) => {
        setConfig(result);
        setStage("intro");
      })
      .catch((error: Error) => {
        setMessage(error.message);
        setStage("error");
      });
  }, [inviteToken]);

  const testAudio = useCallback(async () => {
    setCheckingAudio(true);
    setAudioPlayed(false);
    setAudioReady(false);
    setMessage("");
    try {
      const audioContext = new AudioContext();
      await audioContext.resume();
      const oscillator = audioContext.createOscillator();
      const gain = audioContext.createGain();
      oscillator.type = "sine";
      oscillator.frequency.value = 740;
      gain.gain.setValueAtTime(0.22, audioContext.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, audioContext.currentTime + 0.7);
      oscillator.connect(gain).connect(audioContext.destination);
      oscillator.start();
      oscillator.stop(audioContext.currentTime + 0.7);
      await new Promise((resolve) => setTimeout(resolve, 800));
      await audioContext.close();
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: false });
      setMicrophoneReady(stream.getAudioTracks().length > 0);
      stream.getTracks().forEach((track) => track.stop());
      setAudioPlayed(true);
      setMessage("O microfone respondeu. Você ouviu o som?");
    } catch {
      setMicrophoneReady(false);
      setAudioReady(false);
      setAudioPlayed(false);
      setMessage("Não conseguimos acessar o microfone. Confira a permissão do navegador.");
    } finally {
      setCheckingAudio(false);
    }
  }, []);

  const begin = useCallback(async () => {
    if (!config || !accepted || !microphoneReady || !audioReady) return;
    setMessage("");
    try {
      await api(`/v1/public/interviews/${encodeURIComponent(inviteToken)}/consent`, {
        method: "POST",
        body: JSON.stringify({
          notice_version: config.notice_version,
          accepted: true,
          microphone_ready: microphoneReady,
          audio_output_ready: audioReady,
        }),
      });
      const started = await api<StartResponse>(
        `/v1/public/interviews/${encodeURIComponent(inviteToken)}/start`,
        { method: "POST" },
      );
      sessionStorage.setItem(storageKey, started.resume_token);
      await connectVoice(started);
      setSession(started);
      setStage("interview");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Não foi possível iniciar.");
    }
  }, [accepted, audioReady, config, connectVoice, inviteToken, microphoneReady, storageKey]);

  const reconnect = useCallback(async () => {
    const resumeToken = sessionStorage.getItem(storageKey);
    if (!resumeToken) {
      setMessage("Não há uma sessão disponível para retomar neste dispositivo.");
      return;
    }
    try {
      const resumed = await api<StartResponse>("/v1/public/interviews/resume", {
        method: "POST",
        body: JSON.stringify({ resume_token: resumeToken }),
      });
      sessionStorage.setItem(storageKey, resumed.resume_token);
      await connectVoice(resumed);
      setSession(resumed);
      setStage("interview");
      setMessage("");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Não foi possível retomar.");
    }
  }, [connectVoice, storageKey]);

  useEffect(() => {
    if (stage !== "interview" || !session) return;
    const timer = window.setInterval(() => setElapsed((value) => value + 1), 1_000);
    const heartbeat = window.setInterval(() => {
      const resumeToken = sessionStorage.getItem(storageKey);
      if (!resumeToken) return;
      api("/v1/public/interviews/heartbeat", {
        method: "POST",
        body: JSON.stringify({ resume_token: resumeToken }),
      }).catch(() => setStage("disconnected"));
    }, 15_000);
    return () => {
      window.clearInterval(timer);
      window.clearInterval(heartbeat);
    };
  }, [session, stage, storageKey]);

  const complete = useCallback(async () => {
    if (!window.confirm("Deseja encerrar e enviar esta entrevista?")) return;
    const resumeToken = sessionStorage.getItem(storageKey);
    if (!resumeToken) return;
    try {
      await api("/v1/public/interviews/complete", {
        method: "POST",
        body: JSON.stringify({ resume_token: resumeToken }),
      });
      sessionStorage.removeItem(storageKey);
      const room = roomRef.current;
      roomRef.current = null;
      room?.disconnect();
      setStage("completed");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Não foi possível concluir.");
    }
  }, [storageKey]);

  const minutes = String(Math.floor(elapsed / 60)).padStart(2, "0");
  const seconds = String(elapsed % 60).padStart(2, "0");

  return (
    <main className="candidate-shell">
      <header className="candidate-brand" aria-label="IA-RH">
        <span className="brand-mark" aria-hidden="true">IR</span>
        <span>IA-RH</span>
        <span className="secure-label">Ambiente seguro</span>
      </header>

      <section className="interview-card" aria-live="polite">
        {stage === "loading" && <StatusPanel label="Preparando seu acesso…" />}

        {stage === "intro" && config && (
          <>
            <StepLabel current={1} label="Antes de começar" />
            <h1>Sua entrevista, no seu ritmo.</h1>
            <p className="lead">Você conversará com uma inteligência artificial seguindo perguntas definidas pela equipe recrutadora.</p>
            <div className="notice-grid">
              <Notice number="01" title="Decisão humana">A IA organiza a conversa. A decisão de contratação é sempre feita por pessoas.</Notice>
              <Notice number="02" title="Privacidade">Seu áudio não é armazenado. Apenas a transcrição final por turnos é registrada.</Notice>
              <Notice number="03" title="Duração">Reserve de 10 a 20 minutos em um lugar tranquilo e com conexão estável.</Notice>
            </div>
            <label className="consent-check">
              <input type="checkbox" checked={accepted} onChange={(event) => setAccepted(event.target.checked)} />
              <span>Li e concordo com o aviso de uso de IA e tratamento dos dados nesta entrevista.</span>
            </label>
            <button className="primary-button" disabled={!accepted} onClick={() => setStage("preflight")}>Continuar para o teste de áudio</button>
          </>
        )}

        {stage === "preflight" && (
          <>
            <StepLabel current={2} label="Teste de áudio" />
            <h1>Vamos conferir seu som.</h1>
            <p className="lead">O teste acontece somente neste dispositivo e não fica gravado.</p>
            <div className="audio-panel">
              <div className={`audio-orb ${microphoneReady && audioReady ? "is-ready" : ""}`} aria-hidden="true"><span /></div>
              <div>
                <strong>{microphoneReady && audioReady ? "Tudo pronto" : "Microfone e alto-falante"}</strong>
                <p>{message || "Ao testar, o navegador solicitará acesso ao microfone e tocará um som curto."}</p>
              </div>
            </div>
            <div className="button-row">
              <button className="secondary-button" onClick={testAudio} disabled={checkingAudio}>{checkingAudio ? "Testando…" : "Testar meu áudio"}</button>
              {audioPlayed && !audioReady && (
                <button className="secondary-button" onClick={() => {
                  setAudioReady(true);
                  setMessage("Áudio confirmado. Microfone e alto-falante estão prontos.");
                }}>Sim, ouvi o som</button>
              )}
              <button className="primary-button" onClick={begin} disabled={!microphoneReady || !audioReady}>Iniciar entrevista</button>
            </div>
          </>
        )}

        {stage === "interview" && (
          <>
            <div className="session-bar"><span className="live-dot" /> Entrevista em andamento <time>{minutes}:{seconds}</time></div>
            <div className="conversation-stage">
              <div className="voice-pulse" aria-hidden="true"><i /><i /><i /><i /><i /></div>
              <span className="agent-state">Entrevistador conectado</span>
              <h1>Ouça a pergunta e responda naturalmente.</h1>
              <p>Fale com naturalidade. Se a conexão cair, você poderá retomar do último ponto confirmado.</p>
            </div>
            <div className="privacy-note">Nenhum áudio está sendo armazenado.</div>
            <button className="danger-link" onClick={complete}>Encerrar entrevista</button>
          </>
        )}

        {stage === "disconnected" && (
          <>
            <StepLabel current={3} label="Conexão interrompida" />
            <h1>Sua entrevista está segura.</h1>
            <p className="lead">Guardamos o último ponto confirmado. Verifique sua internet e retome quando estiver pronto.</p>
            <button className="primary-button" onClick={reconnect}>Retomar entrevista</button>
            {message && <p className="form-message error">{message}</p>}
          </>
        )}

        {stage === "completed" && (
          <div className="completion-panel">
            <span className="completion-check" aria-hidden="true">✓</span>
            <StepLabel current={4} label="Concluída" />
            <h1>Obrigado pela sua participação.</h1>
            <p className="lead">A equipe responsável analisará as evidências e entrará em contato sobre os próximos passos. Esta tela já pode ser fechada.</p>
          </div>
        )}

        {stage === "error" && (
          <>
            <StepLabel current={0} label="Acesso indisponível" />
            <h1>Não conseguimos abrir este convite.</h1>
            <p className="lead">{message}</p>
          </>
        )}
      </section>
      <footer className="candidate-footer">Precisa de uma alternativa acessível? Entre em contato com a equipe que enviou o convite.</footer>
    </main>
  );
}

function StepLabel({ current, label }: { current: number; label: string }) {
  return <div className="step-label"><span>{String(current).padStart(2, "0")}</span>{label}</div>;
}

function Notice({ number, title, children }: { number: string; title: string; children: ReactNode }) {
  return <article className="notice-item"><span>{number}</span><div><h2>{title}</h2><p>{children}</p></div></article>;
}

function StatusPanel({ label }: { label: string }) {
  return <div className="status-panel"><div className="loading-ring" aria-hidden="true" /><p>{label}</p></div>;
}
