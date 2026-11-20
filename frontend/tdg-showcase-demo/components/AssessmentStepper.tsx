"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowLeft, ArrowRight, Circle, FileText, LoaderCircle, Mic, RotateCcw, Sparkles, Square, Video, Waves } from "lucide-react";
import { Button } from "@/components/Button";
import { MirrorPanel } from "@/components/MirrorPanel";
import { SurfaceRipples } from "@/components/SurfaceRipples";
import { AssessmentAnswers, assessmentQuestions, sampleStudentReflection } from "@/data/demoAssessment";
import { submitAssessment, submitVideoAssessment, submitVoiceAssessment } from "@/lib/api-client";
import { blankAnswers, saveAssessmentAnswers } from "@/lib/demo-state";
import { useSampleAccess } from "@/lib/useSampleAccess";
import { cx } from "@/lib/utils";

type Modality = "video" | "voice" | "text";
const MAX_RECORDING_SECONDS = 120;

const visibleQuestions = assessmentQuestions.filter((item) => item.id !== "freeReflection");

function ReflectionModeHeader({
  icon: Icon,
  label,
  title,
  description
}: {
  icon: typeof Video;
  label: string;
  title: string;
  description: string;
}) {
  return (
    <div className="mx-auto mb-7 max-w-xl text-center">
      <span className="mx-auto flex h-11 w-11 items-center justify-center rounded-xl border border-reef/14 bg-white/70 text-reef shadow-soft">
        <Icon aria-hidden="true" className="h-5 w-5" />
      </span>
      <p className="mt-3 text-sm font-semibold text-reef">{label}</p>
      <h2 className="mt-2 text-balance text-3xl font-semibold leading-tight text-ink md:text-4xl">
        {title}
      </h2>
      <p className="mx-auto mt-3 max-w-md text-sm leading-6 text-ink/54">{description}</p>
    </div>
  );
}

const modalities: Array<{
  id: Modality;
  title: string;
  line: string;
  status: string;
  icon: typeof Video;
}> = [
  {
    id: "video",
    title: "Record video",
    line: "Record a short video and voice reflection.",
    status: "Available now",
    icon: Video
  },
  {
    id: "voice",
    title: "Record voice",
    line: "Use your voice, with no camera.",
    status: "Available now",
    icon: Mic
  },
  {
    id: "text",
    title: "Write text",
    line: "Type your reflection.",
    status: "Available now",
    icon: FileText
  }
];

export function AssessmentStepper() {
  const router = useRouter();
  const canUseSamples = useSampleAccess();
  const [step, setStep] = useState(0);
  const [ripple, setRipple] = useState(0);
  const [finishing, setFinishing] = useState(false);
  const [fallbackNotice, setFallbackNotice] = useState("");
  const [answers, setAnswers] = useState(blankAnswers);
  const [modality, setModality] = useState<Modality>("text");
  const [cameraStream, setCameraStream] = useState<MediaStream | null>(null);
  const [voiceStream, setVoiceStream] = useState<MediaStream | null>(null);
  const [recording, setRecording] = useState(false);
  const [voiceRecording, setVoiceRecording] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [videoBlob, setVideoBlob] = useState<Blob | null>(null);
  const [voiceBlob, setVoiceBlob] = useState<Blob | null>(null);
  const [voiceLevels, setVoiceLevels] = useState<number[]>(Array(32).fill(0));
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [recordingError, setRecordingError] = useState("");
  const videoElement = useRef<HTMLVideoElement>(null);
  const videoRecorder = useRef<MediaRecorder | null>(null);
  const audioRecorder = useRef<MediaRecorder | null>(null);
  const voiceRecorder = useRef<MediaRecorder | null>(null);
  const voiceChunks = useRef<Blob[]>([]);
  const voiceAnalyser = useRef<AnalyserNode | null>(null);
  const voiceAudioContext = useRef<AudioContext | null>(null);
  const videoChunks = useRef<Blob[]>([]);
  const audioChunks = useRef<Blob[]>([]);
  const videoBlobRef = useRef<Blob | null>(null);
  const audioBlobRef = useRef<Blob | null>(null);
  const autoSubmitVideoRef = useRef(false);
  const autoSubmitVoiceRef = useRef(false);
  const recordingStartedAt = useRef(0);
  const question = visibleQuestions[step];
  const clarity = useMemo(() => 0.62 + step * 0.08, [step]);

  useEffect(() => {
    if (videoElement.current && cameraStream) {
      videoElement.current.srcObject = cameraStream;
    }
  }, [cameraStream]);

  useEffect(() => () => {
    cameraStream?.getTracks().forEach((track) => track.stop());
    if (previewUrl) URL.revokeObjectURL(previewUrl);
  }, [cameraStream, previewUrl]);

  useEffect(() => () => {
    voiceStream?.getTracks().forEach((track) => track.stop());
  }, [voiceStream]);

  useEffect(() => () => {
    if (voiceAudioContext.current && voiceAudioContext.current.state !== "closed") {
      void voiceAudioContext.current.close();
    }
  }, []);

  useEffect(() => {
    if (!recording) return;
    const timer = window.setInterval(() => {
      const elapsed = Math.floor((Date.now() - recordingStartedAt.current) / 1000);
      setRecordingSeconds(elapsed);
      if (elapsed >= MAX_RECORDING_SECONDS) {
        setRecordingSeconds(MAX_RECORDING_SECONDS);
        autoSubmitVideoRef.current = true;
        if (videoRecorder.current?.state === "recording") videoRecorder.current.stop();
        if (audioRecorder.current?.state === "recording") audioRecorder.current.stop();
        cameraStream?.getTracks().forEach((track) => track.stop());
        setCameraStream(null);
      }
    }, 250);
    return () => window.clearInterval(timer);
  }, [recording, cameraStream]);

  useEffect(() => {
    if (!voiceRecording || !voiceAnalyser.current) return;
    const analyser = voiceAnalyser.current;
    const spectrum = new Uint8Array(analyser.frequencyBinCount);
    let active = true;
    let lastUpdate = 0;
    let frame = 0;

    function update(now: number) {
      if (!active) return;
      if (voiceAudioContext.current?.state === "suspended") {
        void voiceAudioContext.current.resume();
      }
      analyser.getByteFrequencyData(spectrum);
      if (now - lastUpdate >= 70) {
        const bars = Array.from({ length: 32 }, (_, index) => {
          const start = Math.max(1, Math.floor((index / 32) * spectrum.length));
          const end = Math.max(start + 1, Math.floor(((index + 1) / 32) * spectrum.length));
          let energy = 0;
          for (let bin = start; bin < end; bin += 1) {
            const magnitude = spectrum[bin] / 255;
            energy += magnitude * magnitude;
          }
          const bandLevel = Math.sqrt(energy / (end - start));
          return bandLevel <= 0.035 ? 0 : Math.min(1, (bandLevel - 0.035) * 3.5);
        });
        setVoiceLevels(bars);
        lastUpdate = now;
      }
      frame = window.requestAnimationFrame(update);
    }

    frame = window.requestAnimationFrame(update);
    return () => {
      active = false;
      window.cancelAnimationFrame(frame);
    };
  }, [voiceRecording]);

  useEffect(() => {
    if (!voiceRecording) return;
    const timer = window.setInterval(() => {
      const elapsed = Math.floor((Date.now() - recordingStartedAt.current) / 1000);
      setRecordingSeconds(elapsed);
      if (elapsed >= MAX_RECORDING_SECONDS) {
        setRecordingSeconds(MAX_RECORDING_SECONDS);
        autoSubmitVoiceRef.current = true;
        if (voiceRecorder.current?.state === "recording") voiceRecorder.current.stop();
        voiceStream?.getTracks().forEach((track) => track.stop());
      }
    }, 250);
    return () => window.clearInterval(timer);
  }, [voiceRecording, voiceStream]);

  function updateAnswer(value: string) {
    setAnswers((current) => ({ ...current, [question.id]: value }));
  }

  function move(nextStep: number) {
    setRipple((current) => current + 1);
    setStep(nextStep);
  }

  function loadSampleReflection() {
    setAnswers(sampleStudentReflection);
    setStep(0);
    setRipple((current) => current + 1);
    setModality("text");
    setFallbackNotice("Sample loaded.");
  }

  function stopRecording() {
    if (videoRecorder.current?.state === "recording") videoRecorder.current.stop();
    if (audioRecorder.current?.state === "recording") audioRecorder.current.stop();
    cameraStream?.getTracks().forEach((track) => track.stop());
    setCameraStream(null);
  }

  function stopVoiceRecording() {
    if (voiceRecorder.current?.state === "recording") voiceRecorder.current.stop();
    voiceStream?.getTracks().forEach((track) => track.stop());
  }

  function submitVideoWhenReady() {
    const video = videoBlobRef.current;
    const audio = audioBlobRef.current;
    if (!autoSubmitVideoRef.current || !video || !audio) return;
    autoSubmitVideoRef.current = false;
    void submitRecording(video, audio);
  }

  async function startVoiceRecording() {
    setRecordingError("");
    setVoiceBlob(null);
    autoSubmitVoiceRef.current = false;
    setRecordingSeconds(0);
    setVoiceLevels(Array(32).fill(0));

    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setRecordingError("Voice recording is not supported in this browser. Try a recent version of Chrome, Edge, or Firefox.");
      return;
    }

    let stream: MediaStream | null = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: false });
      const audioType = ["audio/webm;codecs=opus", "audio/webm"]
        .find((type) => MediaRecorder.isTypeSupported(type));
      const recorder = new MediaRecorder(stream, audioType ? { mimeType: audioType } : undefined);
      const context = new AudioContext();
      voiceAudioContext.current = context;
      await context.resume();
      const analyser = context.createAnalyser();
      analyser.fftSize = 1024;
      analyser.minDecibels = -85;
      analyser.maxDecibels = -25;
      analyser.smoothingTimeConstant = 0.55;
      const source = context.createMediaStreamSource(stream);
      const silentOutput = context.createGain();
      silentOutput.gain.value = 0;
      source.connect(analyser);
      analyser.connect(silentOutput);
      silentOutput.connect(context.destination);

      voiceChunks.current = [];
      recorder.ondataavailable = (event) => {
        if (event.data.size) voiceChunks.current.push(event.data);
      };
      recorder.onstop = () => {
        const blob = new Blob(voiceChunks.current, { type: recorder.mimeType || "audio/webm" });
        if (blob.size) {
          setVoiceBlob(blob);
          if (autoSubmitVoiceRef.current) {
            autoSubmitVoiceRef.current = false;
            void submitVoiceRecording(blob);
          }
        }
        setVoiceRecording(false);
        setVoiceLevels(Array(32).fill(0));
        setVoiceStream(null);
        voiceAnalyser.current = null;
        const context = voiceAudioContext.current;
        voiceAudioContext.current = null;
        if (context && context.state !== "closed") void context.close();
      };

      voiceRecorder.current = recorder;
      voiceAnalyser.current = analyser;
      setVoiceStream(stream);
      recordingStartedAt.current = Date.now();
      recorder.start(1000);
      setVoiceRecording(true);
    } catch (error) {
      stream?.getTracks().forEach((track) => track.stop());
      if (voiceAudioContext.current && voiceAudioContext.current.state !== "closed") {
        void voiceAudioContext.current.close();
        voiceAudioContext.current = null;
      }
      const message = error instanceof Error ? error.message : "Microphone access was not available.";
      setRecordingError(message);
    }
  }

  async function submitVoiceRecording(recordingBlob = voiceBlob) {
    if (!recordingBlob) return;
    setFinishing(true);
    setRecordingError("");
    try {
      await submitVoiceAssessment(recordingBlob);
      window.sessionStorage.setItem("tdg-last-report-kind", "assessment");
      window.setTimeout(() => router.push("/report"), 520);
    } catch (error) {
      setRecordingError(error instanceof Error ? error.message : "The voice recording could not be submitted.");
      setFinishing(false);
    }
  }

  async function startRecording() {
    setRecordingError("");
    setVideoBlob(null);
    setAudioBlob(null);
    videoBlobRef.current = null;
    audioBlobRef.current = null;
    autoSubmitVideoRef.current = false;
    setRecordingSeconds(0);
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl("");

    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setRecordingError("Video recording is not supported in this browser. Try a recent version of Chrome, Edge, or Firefox.");
      return;
    }

    let stream: MediaStream | null = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user", width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: true
      });
      const videoType = ["video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm"]
        .find((type) => MediaRecorder.isTypeSupported(type));
      const audioType = ["audio/webm;codecs=opus", "audio/webm"]
        .find((type) => MediaRecorder.isTypeSupported(type));
      const videoOptions = videoType ? { mimeType: videoType } : undefined;
      const audioOptions = audioType ? { mimeType: audioType } : undefined;
      const videoMediaRecorder = new MediaRecorder(stream, videoOptions);
      const audioMediaRecorder = new MediaRecorder(new MediaStream(stream.getAudioTracks()), audioOptions);

      videoChunks.current = [];
      audioChunks.current = [];
      videoMediaRecorder.ondataavailable = (event) => {
        if (event.data.size) videoChunks.current.push(event.data);
      };
      audioMediaRecorder.ondataavailable = (event) => {
        if (event.data.size) audioChunks.current.push(event.data);
      };
      videoMediaRecorder.onstop = () => {
        const blob = new Blob(videoChunks.current, { type: videoMediaRecorder.mimeType || "video/webm" });
        if (blob.size) {
          videoBlobRef.current = blob;
          setVideoBlob(blob);
          setPreviewUrl(URL.createObjectURL(blob));
        }
        setRecording(false);
        submitVideoWhenReady();
      };
      audioMediaRecorder.onstop = () => {
        const blob = new Blob(audioChunks.current, { type: audioMediaRecorder.mimeType || "audio/webm" });
        audioBlobRef.current = blob;
        setAudioBlob(blob);
        submitVideoWhenReady();
      };

      videoRecorder.current = videoMediaRecorder;
      audioRecorder.current = audioMediaRecorder;
      setCameraStream(stream);
      recordingStartedAt.current = Date.now();
      videoMediaRecorder.start(1000);
      audioMediaRecorder.start(1000);
      setRecording(true);
    } catch (error) {
      stream?.getTracks().forEach((track) => track.stop());
      const message = error instanceof Error ? error.message : "Camera and microphone access was not available.";
      setRecordingError(message);
    }
  }

  async function submitRecording(video = videoBlob, audio = audioBlob) {
    if (!video || !audio) return;
    setFinishing(true);
    setRecordingError("");
    try {
      await submitVideoAssessment(video, audio);
      window.sessionStorage.setItem("tdg-last-report-kind", "assessment");
      window.setTimeout(() => router.push("/report"), 520);
    } catch (error) {
      setRecordingError(error instanceof Error ? error.message : "The recording could not be submitted.");
      setFinishing(false);
    }
  }

  function discardRecording() {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl("");
    setVideoBlob(null);
    setAudioBlob(null);
    videoBlobRef.current = null;
    audioBlobRef.current = null;
    autoSubmitVideoRef.current = false;
    setRecordingSeconds(0);
  }

  const recordingTime = `${Math.floor(recordingSeconds / 60)}:${String(recordingSeconds % 60).padStart(2, "0")}`;

  async function submitAnswers(nextAnswers: AssessmentAnswers) {
    setFinishing(true);
    try {
      await submitAssessment(nextAnswers);
      saveAssessmentAnswers(nextAnswers);
      window.sessionStorage.setItem("tdg-last-report-kind", "assessment");
      setFallbackNotice("Using local backend.");
    } catch (error) {
      setFallbackNotice(error instanceof Error ? error.message : "Assessment failed. Please try again.");
      setFinishing(false);
      return;
    }
    window.setTimeout(() => router.push("/report"), 520);
  }

  async function next() {
    setRipple((current) => current + 1);
    if (step < visibleQuestions.length - 1) {
      setStep((current) => current + 1);
      return;
    }

    await submitAnswers(answers);
  }

  return (
    <section className="relative mx-auto min-h-[calc(100vh-8rem)] max-w-5xl px-5 py-12">
      {finishing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#edf8f7] px-5" role="status" aria-live="polite">
          <div className="flex max-w-sm flex-col items-center rounded-[1.5rem] border border-reef/18 bg-white px-8 py-7 text-center shadow-[0_24px_90px_rgba(17,67,83,0.24)]">
            <LoaderCircle aria-hidden="true" className="h-10 w-10 animate-spin text-reef" />
            <p className="mt-4 text-lg font-semibold text-ink">Generating your report</p>
            <p className="mt-2 text-sm leading-6 text-ink/56">Your reflection is being analyzed. This may take a moment.</p>
          </div>
        </div>
      )}
      <SurfaceRipples className="absolute inset-0" intensity="clear" pulseKey={ripple} />
      <div className="relative">
        <div className="mx-auto mb-8 max-w-3xl text-center">
          <p className="text-sm font-semibold text-reef">Assessment</p>
          <h1 className="mt-3 text-balance text-5xl font-semibold leading-[1.04] text-ink md:text-7xl">
            Start your assessment.
          </h1>
          <p className="mx-auto mt-4 max-w-xl text-lg leading-8 text-ink/56">
            Choose how you want to reflect today.
          </p>
        </div>

        <div className="mx-auto mb-5 grid max-w-4xl gap-3 md:grid-cols-3">
          {modalities.map((item) => {
            const Icon = item.icon;
            const active = item.id === modality;
            return (
              <button
                className={cx(
                  "flex h-full min-h-[12rem] flex-col rounded-[1.7rem] border p-5 text-left shadow-[0_22px_70px_rgba(17,67,83,0.12)] backdrop-blur-2xl transition hover:-translate-y-0.5",
                  active
                    ? "border-reef/28 bg-white/74"
                    : "border-white/58 bg-white/42 hover:bg-white/58"
                )}
                key={item.id}
                onClick={() => {
                  setModality(item.id);
                  setFallbackNotice("");
                }}
                type="button"
              >
                <span className={cx(
                  "flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl",
                  active ? "bg-reef text-white" : "bg-reef/10 text-reef"
                )}>
                  <Icon aria-hidden="true" className="h-5 w-5" />
                </span>
                <h2 className="mt-5 text-2xl font-semibold text-ink">{item.title}</h2>
                <p className="mt-2 min-h-12 text-sm leading-6 text-ink/58">{item.line}</p>
                <p className={cx(
                  "mt-auto inline-flex min-h-7 items-center self-start rounded-full px-3 py-1 text-xs font-semibold",
                  "bg-reef/10 text-reef"
                )}>
                  {item.status}
                </p>
              </button>
            );
          })}
        </div>

        <MirrorPanel clarity={clarity} className="mx-auto w-full max-w-3xl">
          {modality === "video" ? (
            <div className="py-6 text-center">
              <ReflectionModeHeader
                icon={Video}
                label="Video reflection"
                title="Record a moment in your own words."
                description="Camera and microphone stay on this page. Recordings are sent to the assessment service when you submit."
              />

              <div className="mx-auto mt-6 max-w-2xl overflow-hidden rounded-xl border border-white/60 bg-[#122a32] shadow-soft">
                {previewUrl ? (
                  <video className="aspect-video w-full object-cover" controls playsInline src={previewUrl} />
                ) : (
                  <video
                    aria-label="Camera preview"
                    autoPlay
                    className="aspect-video w-full object-cover"
                    muted
                    playsInline
                    ref={videoElement}
                  />
                )}
              </div>

              <div className="mt-4 flex flex-wrap items-center justify-center gap-3 text-sm text-ink/62">
                <span className="inline-flex items-center gap-2"><Video aria-hidden="true" className="h-4 w-4 text-reef" /> Camera</span>
                <span aria-hidden="true" className="text-ink/25">/</span>
                <span className="inline-flex items-center gap-2"><Mic aria-hidden="true" className="h-4 w-4 text-reef" /> Microphone</span>
                {recording && <span className="ml-1 inline-flex items-center gap-2 font-semibold tabular-nums text-[#bd493e]"><Circle aria-hidden="true" className="h-3 w-3 fill-current" /> {recordingTime} / 2:00</span>}
                {videoBlob && !recording && <span className="font-semibold text-reef">Recording ready</span>}
              </div>

              {recordingError && <p className="mx-auto mt-4 max-w-xl text-sm leading-6 text-[#a13531]" role="alert">{recordingError}</p>}

              <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
                {!recording && !videoBlob && (
                  <Button disabled={finishing} onClick={startRecording}>
                    <Circle aria-hidden="true" className="h-4 w-4 fill-current" /> Start recording
                  </Button>
                )}
                {recording && (
                  <Button onClick={stopRecording} variant="secondary">
                    <Square aria-hidden="true" className="h-4 w-4 fill-current" /> Stop recording
                  </Button>
                )}
                {videoBlob && !recording && (
                  <>
                    <Button disabled={finishing} onClick={discardRecording} variant="ghost">
                      <RotateCcw aria-hidden="true" className="h-4 w-4" /> Record again
                    </Button>
                    <Button disabled={finishing || !audioBlob} onClick={() => submitRecording()}>
                      {finishing ? <><LoaderCircle aria-hidden="true" className="h-4 w-4 animate-spin" /> Sending...</> : "Send for assessment"}
                      {!finishing && <ArrowRight aria-hidden="true" className="h-4 w-4" />}
                    </Button>
                  </>
                )}
              </div>
              <Button className="mt-4" disabled={recording || finishing} onClick={() => setModality("text")} variant="ghost">
                Write text <ArrowRight aria-hidden="true" className="h-4 w-4" />
              </Button>
            </div>
          ) : modality === "voice" ? (
            <div className="py-6 text-center">
              <ReflectionModeHeader
                icon={Mic}
                label="Voice reflection"
                title="Let your voice take shape."
                description="Only your microphone is used. The live sound pattern responds to your voice while you record."
              />

              <div className="mx-auto mt-8 flex aspect-[16/8] max-w-2xl items-center justify-center overflow-hidden rounded-xl border border-white/60 bg-[#173b42] px-8 shadow-soft">
                <div aria-label="Live sound visualization" className="flex h-full w-full items-center justify-center gap-1.5" role="img">
                  {voiceLevels.map((level, index) => (
                    <span
                      className="w-1.5 rounded-full bg-[#9ce4d6] transition-[height,opacity] duration-75"
                      key={index}
                      style={{
                        height: `${Math.max(4, level * 112)}px`,
                        opacity: 0.28 + level * 0.72
                      }}
                    />
                  ))}
                </div>
              </div>

              <div className="mt-4 flex items-center justify-center gap-3 text-sm text-ink/62">
                <Waves aria-hidden="true" className="h-4 w-4 text-reef" />
                <span>{voiceRecording ? `${recordingTime} / 2:00` : voiceBlob ? "Recording ready" : "Microphone only"}</span>
              </div>

              {recordingError && <p className="mx-auto mt-4 max-w-xl text-sm leading-6 text-[#a13531]" role="alert">{recordingError}</p>}

              <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
                {!voiceRecording && !voiceBlob && (
                  <Button disabled={finishing} onClick={startVoiceRecording}>
                    <Mic aria-hidden="true" className="h-4 w-4" /> Start recording
                  </Button>
                )}
                {voiceRecording && (
                  <Button onClick={stopVoiceRecording} variant="secondary">
                    <Square aria-hidden="true" className="h-4 w-4 fill-current" /> Stop recording
                  </Button>
                )}
                {voiceBlob && !voiceRecording && (
                  <>
                    <Button disabled={finishing} onClick={() => setVoiceBlob(null)} variant="ghost">
                      <RotateCcw aria-hidden="true" className="h-4 w-4" /> Record again
                    </Button>
                    <Button disabled={finishing} onClick={() => submitVoiceRecording()}>
                      {finishing ? <><LoaderCircle aria-hidden="true" className="h-4 w-4 animate-spin" /> Sending...</> : "Send for assessment"}
                      {!finishing && <ArrowRight aria-hidden="true" className="h-4 w-4" />}
                    </Button>
                  </>
                )}
              </div>
              <Button className="mt-4" disabled={voiceRecording || finishing} onClick={() => setModality("text")} variant="ghost">
                Write text <ArrowRight aria-hidden="true" className="h-4 w-4" />
              </Button>
            </div>
          ) : (
            <>
              <ReflectionModeHeader
                icon={FileText}
                label="Text reflection"
                title="Put your thoughts into words."
                description="Move through each prompt at your own pace. Your answers shape the reflection report."
              />
              <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
                <div className="flex flex-1 gap-1.5">
                  {visibleQuestions.map((item, index) => (
                    <span
                      className={index <= step ? "h-1.5 flex-1 rounded-full bg-reef/70" : "h-1.5 flex-1 rounded-full bg-ink/10"}
                      key={item.id}
                    />
                  ))}
                </div>
                {canUseSamples && (
                  <button
                    className="rounded-full border border-white/58 bg-white/44 px-3 py-1.5 text-xs font-semibold text-ink/54 transition hover:bg-white/68"
                    disabled={finishing}
                    onClick={loadSampleReflection}
                    type="button"
                  >
                    <span className="flex items-center gap-1.5">
                      <Sparkles aria-hidden="true" className="h-3.5 w-3.5 text-reef" />
                      Load sample
                    </span>
                  </button>
                )}
              </div>

              <AnimatePresence mode="wait">
                <motion.div
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -10 }}
                  initial={{ opacity: 0, y: 12 }}
                  key={question.id}
                  transition={{ duration: 0.34, ease: "easeOut" }}
                >
                  <p className="text-xs font-semibold uppercase tracking-normal text-reef">
                    Step {step + 1} of {visibleQuestions.length}
                  </p>
                  <h2 className="mt-3 text-balance text-3xl font-semibold leading-tight text-ink md:text-4xl">
                    {question.question}
                  </h2>
                  <textarea
                    className="mt-6 min-h-[170px] w-full rounded-[1.35rem] border border-white/65 bg-white/62 p-5 text-base leading-7 text-ink shadow-soft outline-none transition placeholder:text-ink/32 focus:border-reef/42 focus:ring-2 focus:ring-reef/18"
                    onChange={(event) => updateAnswer(event.target.value)}
                    placeholder={question.placeholder}
                    value={answers[question.id]}
                  />
                </motion.div>
              </AnimatePresence>

              {fallbackNotice && (
                <p className="mt-4 inline-flex rounded-full border border-white/54 bg-white/42 px-3 py-2 text-xs font-semibold text-ink/52">
                  {fallbackNotice}
                </p>
              )}

              <div className="mt-8 flex items-center justify-between gap-3">
                <Button disabled={step === 0 || finishing} onClick={() => move(Math.max(0, step - 1))} variant="ghost">
                  <ArrowLeft aria-hidden="true" className="h-4 w-4" /> Back
                </Button>
                <Button disabled={finishing} onClick={next}>
                  {step === visibleQuestions.length - 1 ? (
                    finishing ? <><LoaderCircle aria-hidden="true" className="h-4 w-4 animate-spin" /> Generating...</> : "Generate report"
                  ) : "Next"}
                  {step < visibleQuestions.length - 1 && <ArrowRight aria-hidden="true" className="h-4 w-4" />}
                </Button>
              </div>
            </>
          )}
        </MirrorPanel>
      </div>
    </section>
  );
}
