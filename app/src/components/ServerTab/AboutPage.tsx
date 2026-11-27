import { AudioWaveform, BookOpen, FileAudio, Mic, Plug, SlidersHorizontal } from 'lucide-react';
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
  { icon: SlidersHorizontal, key: 'applyEffects' },
  { icon: BookOpen, key: 'readDocuments' },
  { icon: FileAudio, key: 'transcribe' },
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
    <div className="rounded-lg border border-border/60 p-4 text-center">
      <div className="text-2xl font-semibold tabular-nums">{value ?? '\u2014'}</div>
      <div className="mt-1 text-xs text-muted-foreground">{label}</div>
    </div>
  );
}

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
      <div className="max-w-2xl mx-auto space-y-10 pb-4">
        <div className="flex flex-col items-center text-center space-y-6 pt-4">
          <FadeIn delay={0}>
            <img src={douyaerWordmark} alt="豆芽儿·聆章" className="w-full max-w-xs object-contain" />
          </FadeIn>

          <h1 className="sr-only">豆芽儿·聆章</h1>

          <FadeIn delay={80}>
            <p className="text-sm text-muted-foreground leading-relaxed max-w-md">
              {t('settings.about.tagline')}
            </p>
          </FadeIn>

          <FadeIn delay={160}>
            <div className="flex flex-wrap items-center justify-center gap-2 text-xs text-muted-foreground">
              <span className="rounded-full border border-border/60 px-2.5 py-1 font-mono">
                {version ? `v${version}` : t('settings.about.versionUnknown')}
              </span>
              <span aria-hidden="true">·</span>
              <span>
                {t('settings.about.createdBy')}: {t('settings.about.creator')}
              </span>
            </div>
          </FadeIn>
        </div>

        <FadeIn delay={240}>
          <section className="space-y-4">
            <h2 className="text-sm font-medium">{t('settings.about.features.title')}</h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {FEATURES.map((feature) => (
                <div key={feature.key} className="rounded-lg border border-border/60 p-4 space-y-2">
                  <feature.icon className="h-5 w-5 shrink-0 text-accent" strokeWidth={2.5} />
                  <div className="text-sm font-medium">
                    {t(`settings.about.features.${feature.key}.title`)}
                  </div>
                  <p className="text-xs text-muted-foreground leading-relaxed">
                    {t(`settings.about.features.${feature.key}.description`)}
                  </p>
                </div>
              ))}
            </div>
          </section>
        </FadeIn>

        <FadeIn delay={320}>
          <section className="space-y-4">
            <h2 className="text-sm font-medium">{t('settings.about.localStats.title')}</h2>
            <div className="grid grid-cols-3 gap-3">
              <StatTile value={voiceCount} label={t('settings.about.localStats.voices')} />
              <StatTile value={modelCount} label={t('settings.about.localStats.models')} />
              <StatTile value={generationCount} label={t('settings.about.localStats.generations')} />
            </div>
            {statsIncomplete && (
              <p className="text-xs text-muted-foreground/70">{t('settings.about.localStats.partial')}</p>
            )}
          </section>
        </FadeIn>

        <FadeIn delay={400}>
          <p className="text-center text-xs text-muted-foreground/60">{t('settings.about.basedOn')}</p>
        </FadeIn>
      </div>
    </>
  );
}
