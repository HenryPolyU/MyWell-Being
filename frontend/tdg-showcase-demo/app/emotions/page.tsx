"use client";

import { useState, useEffect, useRef } from "react";
import Link from "next/link";
import { ArrowLeft, Calendar, Heart, TrendingUp, Plus, X, ChevronLeft, ChevronRight } from "lucide-react";
import { DemoStatusPanel } from "@/components/DemoStatusPanel";
import { LogoutLink } from "@/components/LogoutLink";
import { OceanScene } from "@/components/OceanScene";
import { cx } from "@/lib/utils";

const EMOTIONS = [
  { id: "happy", label: "Happy", emoji: "😊", color: "text-yellow-500" },
  { id: "content", label: "Content", emoji: "😌", color: "text-green-500" },
  { id: "neutral", label: "Neutral", emoji: "😐", color: "text-gray-500" },
  { id: "sad", label: "Sad", emoji: "😢", color: "text-blue-500" },
  { id: "anxious", label: "Anxious", emoji: "😰", color: "text-orange-500" },
  { id: "angry", label: "Angry", emoji: "😠", color: "text-red-500" },
  { id: "tired", label: "Tired", emoji: "😴", color: "text-purple-500" },
  { id: "excited", label: "Excited", emoji: "🤩", color: "text-pink-500" },
  { id: "grateful", label: "Grateful", emoji: "🙏", color: "text-emerald-500" },
  { id: "lonely", label: "Lonely", emoji: "😔", color: "text-indigo-500" },
  { id: "stressed", label: "Stressed", emoji: "😤", color: "text-amber-500" },
  { id: "hopeful", label: "Hopeful", emoji: "🌱", color: "text-lime-500" },
];

const TAG_OPTIONS = [
  { value: "work", label: "Work" },
  { value: "relationship", label: "Relationships" },
  { value: "family", label: "Family" },
  { value: "study", label: "Study" },
  { value: "health", label: "Health" },
  { value: "sleep", label: "Sleep" },
  { value: "social", label: "Social" },
  { value: "exercise", label: "Exercise" },
  { value: "self-care", label: "Self-care" },
  { value: "finances", label: "Finances" },
  { value: "daily-life", label: "Daily life" },
];

interface EmotionEntry {
  id: string;
  date: string;
  emotion: string;
  intensity: number;
  notes: string | null;
  tags: string[];
  created_at: string;
  updated_at: string;
}

interface EmotionStats {
  total_entries: number;
  average_intensity: number;
  emotion_distribution: Record<string, number>;
  recent_entries: EmotionEntry[];
}

function formatDate(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function parseDate(dateStr: string): Date {
  return new Date(dateStr + "T00:00:00");
}

function getMonthName(month: number): string {
  return new Date(2000, month).toLocaleString("default", { month: "long" });
}

export default function EmotionsPage() {
  const [selectedDate, setSelectedDate] = useState<string>(formatDate(new Date()));
  const [currentMonth, setCurrentMonth] = useState<Date>(new Date());
  const [selectedEmotion, setSelectedEmotion] = useState<string>("");
  const [intensity, setIntensity] = useState(5);
  const [notes, setNotes] = useState("");
  const [tags, setTags] = useState<string[]>([]);
  const [entries, setEntries] = useState<EmotionEntry[]>([]);
  const [stats, setStats] = useState<EmotionStats | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [activeTab, setActiveTab] = useState<"log" | "history" | "stats">("log");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const requestGeneration = useRef(0);

  // Fetch entries on mount and when date/month changes
  useEffect(() => {
    const generation = requestGeneration.current;
    fetchEntries(generation, currentMonth);
    fetchStats(generation);
  }, [currentMonth]);

  const fetchEntries = async (generation: number, month: Date) => {
    if (generation !== requestGeneration.current) return;
    setLoading(true);
    try {
      const startOfMonth = new Date(month.getFullYear(), month.getMonth(), 1);
      const endOfMonth = new Date(month.getFullYear(), month.getMonth() + 1, 0);
      
      const response = await fetch(
        `/api/emotions?start_date=${formatDate(startOfMonth)}&end_date=${formatDate(endOfMonth)}`
      );
      if (!response.ok) {
        throw new Error("Failed to load entries");
      }
      const data = await response.json();
      if (generation !== requestGeneration.current) return;
      setEntries(data);
    } catch (err) {
      if (generation === requestGeneration.current) {
        setError("Failed to load entries");
      }
    } finally {
      if (generation === requestGeneration.current) {
        setLoading(false);
      }
    }
  };

  const fetchStats = async (generation: number) => {
    try {
      const response = await fetch("/api/emotions/stats");
      if (!response.ok) {
        throw new Error("Failed to load stats");
      }
      const data = await response.json();
      if (generation !== requestGeneration.current) return;
      setStats(data);
    } catch (err) {
      if (generation === requestGeneration.current) {
        setError("Failed to load stats");
      }
    }
  };

  const saveEntry = async () => {
    if (!selectedEmotion) {
      setError("Please select an emotion");
      return;
    }

    const generation = requestGeneration.current;
    const month = currentMonth;
    setSaving(true);
    setError(null);
    setSuccess(null);

    try {
      const response = await fetch("/api/emotions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          date: selectedDate,
          emotion: selectedEmotion,
          intensity,
          notes: notes || null,
          tags,
        }),
      });

      if (response.ok) {
        if (generation !== requestGeneration.current) return;
        setSuccess("Emotion saved successfully!");
        setSelectedEmotion("");
        setIntensity(5);
        setNotes("");
        setTags([]);
        fetchEntries(generation, month);
        fetchStats(generation);
      } else {
        const errorData = await response.json();
        if (generation === requestGeneration.current) {
          setError(errorData.detail || "Failed to save emotion");
        }
      }
    } catch (err) {
      if (generation === requestGeneration.current) {
        setError("Failed to save emotion");
      }
    } finally {
      setSaving(false);
    }
  };

  const deleteEntry = async (date: string) => {
    if (!confirm("Are you sure you want to delete this entry?")) return;

    const generation = requestGeneration.current;
    const month = currentMonth;
    try {
      const response = await fetch(`/api/emotions/${date}`, {
        method: "DELETE",
      });

      if (response.ok) {
        if (generation !== requestGeneration.current) return;
        setSuccess("Entry deleted");
        fetchEntries(generation, month);
        fetchStats(generation);
      } else {
        if (generation === requestGeneration.current) {
          setError("Failed to delete entry");
        }
      }
    } catch (err) {
      if (generation === requestGeneration.current) {
        setError("Failed to delete entry");
      }
    }
  };

  const toggleTag = (tag: string) => {
    setTags((selectedTags) =>
      selectedTags.includes(tag)
        ? selectedTags.filter((selectedTag) => selectedTag !== tag)
        : [...selectedTags, tag]
    );
  };

  const changeMonth = (month: Date) => {
    requestGeneration.current += 1;
    setCurrentMonth(month);
  };

  const getEntryForDate = (date: string): EmotionEntry | undefined => {
    return entries.find((e) => e.date.split("T")[0] === date);
  };

  const getDaysInMonth = (date: Date): Date[] => {
    const year = date.getFullYear();
    const month = date.getMonth();
    const firstDay = new Date(year, month, 1);
    const lastDay = new Date(year, month + 1, 0);
    const daysInMonth = lastDay.getDate();
    const startingDay = firstDay.getDay();

    const days: Date[] = [];
    // Add previous month's trailing days
    for (let i = startingDay - 1; i >= 0; i--) {
      days.push(new Date(year, month, -i));
    }
    // Add current month's days
    for (let i = 1; i <= daysInMonth; i++) {
      days.push(new Date(year, month, i));
    }
    // Add next month's leading days to fill the grid
    const remaining = (7 - (days.length % 7)) % 7;
    for (let i = 1; i <= remaining; i++) {
      days.push(new Date(year, month + 1, i));
    }
    return days;
  };

  const days = getDaysInMonth(currentMonth);

  return (
    <main className="relative min-h-screen overflow-hidden">
      <OceanScene tone="home" />
      <DemoStatusPanel />
      <LogoutLink className="fixed right-5 top-16 z-30" />
      
      <Link
        className="fixed left-5 top-5 z-10 rounded-full border border-white/58 bg-white/46 px-4 py-2 text-sm font-semibold text-ink/62 shadow-soft backdrop-blur transition hover:bg-white/70"
        href="/experience"
      >
        <ArrowLeft className="inline h-4 w-4 mr-1" /> Back to modes
      </Link>

      <section className="mx-auto flex min-h-screen max-w-6xl flex-col px-5 py-10">
        <div className="mx-auto max-w-4xl">
          <div className="mb-6 text-center">
            <div className="inline-flex items-center gap-2 mb-2">
              <Heart className="h-8 w-8 text-reef" />
              <h1 className="text-3xl font-semibold text-ink">Emotion Tracking</h1>
            </div>
            <p className="text-base text-ink/62">
              Log your daily emotions and discover patterns in your wellbeing journey
            </p>
          </div>

          {/* Tabs */}
          <div className="mb-6 flex gap-2 bg-white/50 rounded-xl p-1 backdrop-blur-xl">
            {[
              { id: "log", label: "Log Emotion", icon: Plus },
              { id: "history", label: "History", icon: Calendar },
              { id: "stats", label: "Insights", icon: TrendingUp },
            ].map((tab) => {
              const Icon = tab.icon;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id as typeof activeTab)}
                  className={cx(
                    "flex-1 flex items-center justify-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition",
                    activeTab === tab.id
                      ? "bg-white/80 text-reef shadow-soft"
                      : "text-ink/60 hover:text-ink/80 hover:bg-white/40"
                  )}
                >
                  <Icon className="h-4 w-4" />
                  {tab.label}
                </button>
              );
            })}
          </div>

          {error && (
            <div className="mb-4 p-4 rounded-lg bg-red-50/80 border border-red-200 text-red-700 text-sm flex items-center justify-between">
              <span>{error}</span>
              <button onClick={() => setError(null)} className="text-red-500 hover:text-red-700">
                <X className="h-4 w-4" />
              </button>
            </div>
          )}

          {success && (
            <div className="mb-4 p-4 rounded-lg bg-green-50/80 border border-green-200 text-green-700 text-sm flex items-center justify-between">
              <span>{success}</span>
              <button onClick={() => setSuccess(null)} className="text-green-500 hover:text-green-700">
                <X className="h-4 w-4" />
              </button>
            </div>
          )}

          {/* Log Emotion Tab */}
          {activeTab === "log" && (
            <div className="mx-auto w-full max-w-[540px] space-y-6">
              {/* Date Selector */}
              <div className="bg-white/60 rounded-2xl p-6 backdrop-blur-xl border border-white/60 shadow-soft">
                <h2 className="text-lg font-semibold text-ink mb-4">Select Date</h2>
                <input
                  type="date"
                  value={selectedDate}
                  onChange={(e) => setSelectedDate(e.target.value)}
                  className="w-full max-w-xs px-4 py-3 rounded-xl border border-white/60 bg-white/80 text-ink focus:outline-none focus:ring-2 focus:ring-reef/50"
                />
              </div>

              {/* Emotion Picker */}
              <div className="bg-white/60 rounded-2xl p-6 backdrop-blur-xl border border-white/60 shadow-soft">
                <h2 className="text-lg font-semibold text-ink mb-4">How are you feeling?</h2>
                <div className="grid grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3">
                  {EMOTIONS.map((emotion) => (
                    <button
                      key={emotion.id}
                      onClick={() => setSelectedEmotion(emotion.id)}
                      className={cx(
                        "relative p-4 rounded-xl border-2 transition-all",
                        selectedEmotion === emotion.id
                          ? "border-reef bg-reef/10 shadow-lg shadow-reef/20"
                          : "border-white/60 bg-white/50 hover:border-reef/50 hover:bg-white/80 hover:scale-105"
                      )}
                    >
                      <span className="text-4xl block mb-1">{emotion.emoji}</span>
                      <span className={cx("text-xs font-medium", emotion.color)}>{emotion.label}</span>
                      {selectedEmotion === emotion.id && (
                        <div className="absolute -top-2 -right-2 h-5 w-5 rounded-full bg-reef flex items-center justify-center">
                          <span className="text-white text-xs">✓</span>
                        </div>
                      )}
                    </button>
                  ))}
                </div>
              </div>

              {/* Intensity Slider */}
              <div className="bg-white/60 rounded-2xl p-6 backdrop-blur-xl border border-white/60 shadow-soft">
                <div className="flex items-center justify-between mb-4">
                  <h2 className="text-lg font-semibold text-ink">Intensity</h2>
                  <span className={cx("text-2xl font-bold", intensity <= 3 ? "text-green-500" : intensity <= 6 ? "text-yellow-500" : "text-red-500")}>
                    {intensity}/10
                  </span>
                </div>
                <input
                  type="range"
                  min="1"
                  max="10"
                  value={intensity}
                  onChange={(e) => setIntensity(Number(e.target.value))}
                  className="w-full h-2 bg-reef/20 rounded-lg appearance-none cursor-pointer accent-reef"
                />
                <div className="flex justify-between text-xs text-ink/50 mt-2">
                  <span>Mild</span>
                  <span>Moderate</span>
                  <span>Intense</span>
                </div>
              </div>

              {/* Tags */}
              <div className="bg-white/60 rounded-2xl p-6 backdrop-blur-xl border border-white/60 shadow-soft">
                <h2 className="text-lg font-semibold text-ink mb-4">Tags (Optional)</h2>
                <div className="flex flex-wrap gap-2">
                  {TAG_OPTIONS.map(({ value, label }) => {
                    const selected = tags.includes(value);
                    return (
                      <button
                        key={value}
                        type="button"
                        aria-pressed={selected}
                        onClick={() => toggleTag(value)}
                        className={cx(
                          "inline-flex min-h-10 items-center gap-2 rounded-full border px-4 py-2 text-sm font-medium transition",
                          selected
                            ? "border-reef bg-reef text-white shadow-soft"
                            : "border-reef/20 bg-white/75 text-ink/70 hover:border-reef/50 hover:bg-reef/5"
                        )}
                      >
                        {label}
                        {selected && <span aria-hidden="true">✓</span>}
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Notes */}
              <div className="bg-white/60 rounded-2xl p-6 backdrop-blur-xl border border-white/60 shadow-soft">
                <h2 className="text-lg font-semibold text-ink mb-4">Notes (Optional)</h2>
                <textarea
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  rows={3}
                  placeholder="What triggered this feeling? Any context you want to remember..."
                  className="w-full px-4 py-3 rounded-xl border border-white/60 bg-white/80 text-ink focus:outline-none focus:ring-2 focus:ring-reef/50 resize-none"
                />
              </div>

              {/* Save Button */}
              <button
                onClick={saveEntry}
                disabled={saving}
                className="w-full py-4 rounded-xl bg-reef text-white font-semibold text-lg hover:bg-reef/90 transition disabled:opacity-50 disabled:cursor-not-allowed shadow-soft"
              >
                {saving ? "Saving..." : "Save Emotion Entry"}
              </button>
            </div>
          )}

          {/* History Tab */}
          {activeTab === "history" && (
            <div className="bg-white/60 rounded-2xl p-6 backdrop-blur-xl border border-white/60 shadow-soft">
              <div className="flex items-center justify-between mb-6">
                <button
                  onClick={() => changeMonth(new Date(currentMonth.getFullYear(), currentMonth.getMonth() - 1))}
                  className="p-2 rounded-lg hover:bg-white/50 transition"
                >
                  <ChevronLeft className="h-5 w-5 text-ink" />
                </button>
                <h2 className="text-xl font-semibold text-ink">
                  {getMonthName(currentMonth.getMonth())} {currentMonth.getFullYear()}
                </h2>
                <button
                  onClick={() => changeMonth(new Date(currentMonth.getFullYear(), currentMonth.getMonth() + 1))}
                  className="p-2 rounded-lg hover:bg-white/50 transition"
                >
                  <ChevronRight className="h-5 w-5 text-ink" />
                </button>
              </div>

              <div className="grid grid-cols-7 gap-1 mb-4">
                {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((day) => (
                  <div key={day} className="text-center text-xs font-semibold text-ink/50 py-2">
                    {day}
                  </div>
                ))}
              </div>

              <div className="grid grid-cols-7 gap-1">
                {days.map((day, index) => {
                  const isCurrentMonth = day.getMonth() === currentMonth.getMonth();
                  const dateStr = formatDate(day);
                  const entry = getEntryForDate(dateStr);
                  const isToday = dateStr === formatDate(new Date());
                  const isSelected = dateStr === selectedDate;

                  return (
                    <button
                      key={index}
                      onClick={() => setSelectedDate(dateStr)}
                      className={cx(
                        "relative aspect-square rounded-lg transition p-1",
                        !isCurrentMonth && "text-ink/20 hover:bg-white/30",
                        isCurrentMonth && "hover:bg-white/50",
                        isToday && "ring-2 ring-reef",
                        isSelected && "ring-2 ring-reef bg-reef/10",
                        entry && "font-semibold"
                      )}
                    >
                      <span className="text-sm">{day.getDate()}</span>
                      {entry && (
                        <div className="absolute bottom-1 left-1/2 -translate-x-1/2 text-2xl">
                          {EMOTIONS.find((e) => e.id === entry.emotion)?.emoji}
                        </div>
                      )}
                    </button>
                  );
                })}
              </div>

              {/* Selected Day Detail */}
              {(() => {
                const selectedEntry = getEntryForDate(selectedDate);
                if (!selectedEntry) return null;

                return (
                  <div className="mt-6 p-4 rounded-xl bg-white/80 border border-white/60">
                    <h3 className="font-semibold text-ink mb-2">
                      {new Date(selectedDate).toLocaleDateString("en-US", {
                        weekday: "long",
                        month: "long",
                        day: "numeric",
                        year: "numeric",
                      })}
                    </h3>
                    <div className="flex items-center gap-4 mb-2">
                      <span className="text-3xl">
                        {EMOTIONS.find((e) => e.id === selectedEntry.emotion)?.emoji}
                      </span>
                      <div>
                        <p className="font-medium text-ink capitalize">{selectedEntry.emotion}</p>
                        <p className="text-sm text-ink/60">Intensity: {selectedEntry.intensity}/10</p>
                      </div>
                    </div>
                    {selectedEntry.notes && (
                      <p className="text-sm text-ink/70 mb-2">{selectedEntry.notes}</p>
                    )}
                    {selectedEntry.tags.length > 0 && (
                      <div className="flex flex-wrap gap-1 mb-2">
                        {selectedEntry.tags.map((tag) => (
                          <span
                            key={tag}
                            className="px-2 py-0.5 rounded text-xs bg-reef/10 text-reef"
                          >
                            {tag}
                          </span>
                        ))}
                      </div>
                    )}
                    <button
                      onClick={() => deleteEntry(selectedDate)}
                      className="text-sm text-red-500 hover:text-red-700"
                    >
                      Delete entry
                    </button>
                  </div>
                );
              })()}
            </div>
          )}

          {/* Stats Tab */}
          {activeTab === "stats" && stats && (
            <div className="space-y-6">
              {/* Summary Cards */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div className="bg-white/60 rounded-2xl p-6 backdrop-blur-xl border border-white/60 shadow-soft text-center">
                  <p className="text-4xl font-bold text-reef">{stats.total_entries}</p>
                  <p className="text-sm text-ink/60 mt-1">Total Entries</p>
                </div>
                <div className="bg-white/60 rounded-2xl p-6 backdrop-blur-xl border border-white/60 shadow-soft text-center">
                  <p className="text-4xl font-bold text-reef">{stats.average_intensity.toFixed(1)}</p>
                  <p className="text-sm text-ink/60 mt-1">Avg Intensity</p>
                </div>
                <div className="bg-white/60 rounded-2xl p-6 backdrop-blur-xl border border-white/60 shadow-soft text-center">
                  <p className="text-4xl font-bold text-reef">
                    {Object.keys(stats.emotion_distribution).length}
                  </p>
                  <p className="text-sm text-ink/60 mt-1">Unique Emotions</p>
                </div>
              </div>

              {/* Emotion Distribution */}
              <div className="bg-white/60 rounded-2xl p-6 backdrop-blur-xl border border-white/60 shadow-soft">
                <h3 className="text-lg font-semibold text-ink mb-4">Emotion Distribution</h3>
                <div className="space-y-3">
                  {Object.entries(stats.emotion_distribution)
                    .sort(([, a], [, b]) => b - a)
                    .map(([emotion, count]) => {
                      const emotionInfo = EMOTIONS.find((e) => e.id === emotion) || {
                        label: emotion,
                        emoji: "😐",
                        color: "text-gray-500",
                      };
                      const percentage = (count / stats.total_entries) * 100;
                      return (
                        <div key={emotion} className="flex items-center gap-4">
                          <span className="text-2xl w-10 text-center">{emotionInfo.emoji}</span>
                          <div className="flex-1 min-w-0">
                            <div className="flex justify-between text-sm mb-1">
                              <span className={cx("font-medium capitalize", emotionInfo.color)}>
                                {emotionInfo.label}
                              </span>
                              <span className="text-ink/60">{count} ({percentage.toFixed(0)}%)</span>
                            </div>
                            <div className="h-2 bg-reef/20 rounded-full overflow-hidden">
                              <div
                                className="h-full bg-reef rounded-full transition-all duration-300"
                                style={{ width: `${percentage}%` }}
                              />
                            </div>
                          </div>
                        </div>
                      );
                    })}
                </div>
              </div>

              {/* Recent Entries */}
              <div className="bg-white/60 rounded-2xl p-6 backdrop-blur-xl border border-white/60 shadow-soft">
                <h3 className="text-lg font-semibold text-ink mb-4">Recent Entries</h3>
                {stats.recent_entries.length === 0 ? (
                  <p className="text-center text-ink/50 py-8">No entries yet. Start logging your emotions!</p>
                ) : (
                  <div className="space-y-3">
                    {stats.recent_entries.map((entry) => {
                      const emotionInfo = EMOTIONS.find((e) => e.id === entry.emotion) || {
                        label: entry.emotion,
                        emoji: "😐",
                        color: "text-gray-500",
                      };
                      return (
                        <div
                          key={entry.id}
                          className="flex items-center gap-4 p-3 rounded-xl bg-white/80 border border-white/60"
                        >
                          <span className="text-2xl">{emotionInfo.emoji}</span>
                          <div className="flex-1 min-w-0">
                            <p className={cx("font-medium capitalize", emotionInfo.color)}>
                              {emotionInfo.label}
                            </p>
                            <p className="text-sm text-ink/60">
                              {new Date(entry.date).toLocaleDateString()} · Intensity: {entry.intensity}/10
                            </p>
                          </div>
                          {entry.notes && (
                            <p className="text-sm text-ink/50 line-clamp-1 max-w-xs">{entry.notes}</p>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </section>
    </main>
  );
}