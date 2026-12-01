import {
  AudioWaveform,
  BookOpen,
  Cpu,
  FileAudio,
  HardDrive,
  Languages,
  Mic,
  Plug,
  SlidersHorizontal,
} from 'lucide-react';
import type { CSSProperties, ReactNode } from 'react';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import douyaerWordmark from '@/assets/douyaer-wordmark.png';
import { useHistory } from '@/lib/hooks/useHistory';
import { useModelStatus } from '@/lib/hooks/useModelStatus';
import { useProfiles } from '@/lib/hooks/useProfiles';
import { usePlatform } from '@/platform/PlatformContext';

const FEATURES = [
  { icon: Mic, key: 'cloneVoice' },
  { icon: AudioWaveform, key: 'generateSpeech' },
  { icon: Languages, key: 'translate' },
  { icon: BookOpen, key: 'readDocuments' },
  { icon: FileAudio, key: 'transcribe' },
  { icon: SlidersHorizontal, key: 'applyEffects' },
  { icon: Cpu, key: 'engines' },
  { icon: HardDrive, key: 'storage' },
  { icon: Plug, key: 'mcp' },
] as const;

function FadeIn({ delay = 0, children }: { delay?: number; children: ReactNode }) {
  return (
    <div
      className="animate-[fadeInUp_0.5s_ease_both]"
      style={{ animationDelay: `${delay}ms` } as CSSProperties}
    >
      {children}
    </div>
  );
}

function StatTile({ value, label }: { value: number | undefined; label: string }) {
  return (
    <div className="rounded-md border border-border/60 px-2 py-2.5 text-center">
      <div className="text-xl font-semibold tabular-nums">{value ?? '\u2014'}</div>
      <div className="mt-0.5 text-xs text-muted-foreground">{label}</div>
    </div>
  );
}

/**
 * The page that introduces the app.
 *
 * The layout is two columns: the identity of the app on the left, what it
 * can do on the right. The page fills the width of the window and stays on
 * one screen at the default window size, so nothing has to be scrolled to
 * be read.
 */
export function AboutPage() {
  const { t } = useTranslation();
  const platform = usePlatform();
  const [version, setVersion] = useState('');
  const { data: profiles } = useProfiles();
  const { data: modelStatus } = useModelStatus();
  const { data: history } = useHistory({ limit: 1 });

  useEffect(() => {
    platform.metadata
      .getVersion()
      .then(setVersion)
      .catch(() => setVersion(''));
  }, [platform]);

  const voiceCount = profiles?.length;
  const modelCount = modelStatus?.models.filter((model) => model.downloaded).length;
  const generationCount = history?.total;
  const statsIncomplete =
    voiceCount === undefined || modelCount === undefined || generationCount === undefined;

  return (
    <>
      <style>{`
        @keyframes fadeInUp {
          from {
            opacity: 0;
            transform: translateY(8px);
          }
          to {
            opacity: 1;
            transform: translateY(0);
          }
        }
      `}</style>
      <div className="flex min-h-full flex-col">
        <div className="my-auto flex flex-col gap-8 lg:flex-row lg:items-start lg:gap-10">
          <div className="w-full shrink-0 space-y-6 lg:w-[320px]">
            <FadeIn delay={0}>
              <div className="flex flex-col items-center gap-4 text-center lg:items-start lg:text-left">
                <img
                  src={douyaerWordmark}
                  alt={t('settings.about.name')}
                  className="w-52 object-contain"
                />

                <h1 className="sr-only">{t('settings.about.name')}</h1>

                <p className="-mt-2 text-sm font-medium tracking-wide text-muted-foreground">
                  {t('settings.about.nameSecondary')}
                </p>

                <p className="text-sm leading-relaxed text-muted-foreground">{t('settings.about.tagline')}</p>

                <div className="flex flex-wrap items-center justify-center gap-2 text-xs text-muted-foreground lg:justify-start">
                  <span className="rounded-full border border-border/60 px-2.5 py-1 font-mono">
                    {version ? `v${version}` : t('settings.about.versionUnknown')}
                  </span>
                  <span aria-hidden="true">·</span>
                  <span>
                    {t('settings.about.createdBy')}: {t('settings.about.creator')}
                  </span>
                </div>
              </div>
            </FadeIn>

            <FadeIn delay={240}>
              <section className="rounded-xl border border-border/60 p-4">
                <h2 className="text-sm font-medium">{t('settings.about.localStats.title')}</h2>
                <div className="mt-3 grid grid-cols-3 gap-2">
                  <StatTile value={voiceCount} label={t('settings.about.localStats.voices')} />
                  <StatTile value={modelCount} label={t('settings.about.localStats.models')} />
                  <StatTile value={generationCount} label={t('settings.about.localStats.generations')} />
                </div>
                {statsIncomplete && (
                  <p className="mt-2 text-xs text-muted-foreground/70">{t('settings.about.localStats.partial')}</p>
                )}
              </section>
            </FadeIn>
          </div>

          <div className="min-w-0 flex-1 space-y-6">
            <FadeIn delay={120}>
              <section>
                <h2 className="text-sm font-medium">{t('settings.about.features.title')}</h2>
                <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {FEATURES.map((feature) => (
                    <div key={feature.key} className="rounded-lg border border-border/60 p-4">
                      <feature.icon className="h-5 w-5 shrink-0 text-accent" strokeWidth={2.5} />
                      <div className="mt-2 text-sm font-medium">
                        {t(`settings.about.features.${feature.key}.title`)}
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                        {t(`settings.about.features.${feature.key}.description`)}
                      </p>
                    </div>
                  ))}
                </div>
              </section>
            </FadeIn>

            <FadeIn delay={320}>
              <p className="text-xs text-muted-foreground/60">{t('settings.about.offlineNote')}</p>
            </FadeIn>
          </div>
        </div>
      </div>
    </>
  );
}
