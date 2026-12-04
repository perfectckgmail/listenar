import { Download, Edit, Sparkles, Wand2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { CircleButton } from '@/components/ui/circle-button';
import type { VoiceProfileResponse } from '@/lib/api/types';
import { useExportProfile } from '@/lib/hooks/useProfiles';
import { cn } from '@/lib/utils/cn';
import { canExportVoice } from '@/lib/utils/voiceArchive';
import { useUIStore } from '@/stores/uiStore';
import { DeleteVoiceButton } from './DeleteVoiceButton';

/** Human-readable display names for preset engine badges. */
const ENGINE_DISPLAY_NAMES: Record<string, string> = {
  kokoro: 'Kokoro',
  qwen_custom_voice: 'CustomVoice',
  qwen_voice_design: 'VoiceDesign',
};

interface ProfileCardProps {
  profile: VoiceProfileResponse;
  disabled?: boolean;
}

export function ProfileCard({ profile, disabled }: ProfileCardProps) {
  const { t } = useTranslation();

  const exportProfile = useExportProfile();
  const setEditingProfileId = useUIStore((state) => state.setEditingProfileId);
  const setProfileDialogOpen = useUIStore((state) => state.setProfileDialogOpen);
  const selectedProfileId = useUIStore((state) => state.selectedProfileId);
  const setSelectedProfileId = useUIStore((state) => state.setSelectedProfileId);

  const isSelected = selectedProfileId === profile.id;

  // A cloned voice without reference audio has nothing to carry to the
  // other machine, so the export is offered but explains itself.
  const canExport = canExportVoice(profile);

  const handleSelect = () => {
    if (disabled && isSelected) {
      setSelectedProfileId(null);
      setTimeout(() => setSelectedProfileId(profile.id), 0);
      return;
    }
    setSelectedProfileId(isSelected ? null : profile.id);
  };

  const handleEdit = () => {
    setEditingProfileId(profile.id);
    setProfileDialogOpen(true);
  };

  const handleExport = (e: React.MouseEvent) => {
    e.stopPropagation();
    exportProfile.mutate({ id: profile.id, name: profile.name });
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    const target = e.target as HTMLElement;
    if (target.closest('button')) return;
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      handleSelect();
    }
  };

  const selectLabel = t(
    isSelected ? 'profiles.card.selectLabelSelected' : 'profiles.card.selectLabel',
    { name: profile.name, language: profile.language },
  );

  return (
    <Card
      className={cn(
        // The height follows the interface scale and the card still grows
        // when the text needs more room than that.
        'cursor-pointer transition-all flex flex-col h-full min-h-[10.125rem]',
        disabled ? 'opacity-40 hover:opacity-60' : 'hover:shadow-md',
        isSelected && !disabled && 'ring-2 border-transparent ring-accent shadow-md',
      )}
      onClick={handleSelect}
      tabIndex={0}
      role="button"
      aria-label={selectLabel}
      aria-pressed={isSelected}
      onKeyDown={handleKeyDown}
    >
      <CardHeader className="p-3 pb-2">
        <CardTitle className="text-base font-medium">
          <span className="break-words">{profile.name}</span>
        </CardTitle>
      </CardHeader>
      <CardContent className="p-3 pt-0 flex flex-col flex-1">
        <p className="text-xs text-muted-foreground mb-1.5 line-clamp-2 leading-relaxed">
          {profile.description || t('profiles.card.noDescription')}
        </p>
        <div className="mb-2 flex flex-wrap items-center gap-1.5">
          <Badge variant="outline" className="text-xs h-5 px-1.5 text-muted-foreground">
            {profile.language}
          </Badge>
          {profile.voice_type === 'preset' && (
            <Badge variant="secondary" className="text-xs h-5 px-1.5">
              {ENGINE_DISPLAY_NAMES[profile.preset_engine ?? ''] ?? profile.preset_engine}
            </Badge>
          )}
          {profile.voice_type === 'designed' && (
            <Badge variant="secondary" className="text-xs h-5 px-1.5">
              {t('profiles.card.designed')}
            </Badge>
          )}
          {profile.effects_chain && profile.effects_chain.length > 0 && (
            <Sparkles className="h-3.5 w-3.5 text-accent fill-accent" />
          )}
          {profile.personality?.trim() && <Wand2 className="h-3.5 w-3.5 text-accent" />}
        </div>
        <div className="flex gap-0.5 justify-end items-end mt-auto">
          <span title={canExport ? t('profiles.card.export') : t('profiles.export.emptyDescription')}>
            <CircleButton
              icon={Download}
              onClick={handleExport}
              disabled={exportProfile.isPending || !canExport}
              aria-label={t('profiles.card.export')}
            />
          </span>
          <CircleButton
            icon={Edit}
            onClick={(e) => {
              e.stopPropagation();
              handleEdit();
            }}
            aria-label={t('profiles.card.edit')}
            title={t('profiles.card.edit')}
          />
          <DeleteVoiceButton profile={profile} />
        </div>
      </CardContent>
    </Card>
  );
}
