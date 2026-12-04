import { useEffect } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { useToast } from '@/components/ui/use-toast';
import { apiClient } from '@/lib/api/client';
import type { VoiceProfileCreate } from '@/lib/api/types';
import { buildVoiceArchiveName } from '@/lib/utils/voiceArchive';
import { usePlatform } from '@/platform/PlatformContext';
import { useUIStore } from '@/stores/uiStore';

export function useProfiles() {
  return useQuery({
    queryKey: ['profiles'],
    queryFn: () => apiClient.listProfiles(),
  });
}

export function useProfile(profileId: string) {
  return useQuery({
    queryKey: ['profiles', profileId],
    queryFn: () => apiClient.getProfile(profileId),
    enabled: !!profileId,
  });
}

export function useCreateProfile() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: VoiceProfileCreate) => apiClient.createProfile(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['profiles'] });
    },
  });
}

export function useUpdateProfile() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ profileId, data }: { profileId: string; data: VoiceProfileCreate }) =>
      apiClient.updateProfile(profileId, data),
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ['profiles'] });
      queryClient.invalidateQueries({
        queryKey: ['profiles', variables.profileId],
      });
    },
  });
}

export function useDeleteProfile() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (profileId: string) => apiClient.deleteProfile(profileId),
    onSuccess: (_, profileId) => {
      queryClient.invalidateQueries({ queryKey: ['profiles'] });
      // Deleting a profile also deletes its generations, which story items
      // reference — both caches still hold rows that no longer exist.
      queryClient.invalidateQueries({ queryKey: ['history'] });
      queryClient.invalidateQueries({ queryKey: ['stories'] });
      // The selected id is persisted in localStorage, so it survives the
      // deletion. Leaving it behind is what made the next generation fail
      // with a bare "Profile not found" instead of an empty voice picker.
      const uiState = useUIStore.getState();
      if (uiState.selectedProfileId === profileId) {
        uiState.setSelectedProfileId(null);
      }
      if (uiState.selectedVoiceId === profileId) {
        uiState.setSelectedVoiceId(null);
      }
    },
  });
}

/**
 * Keep the persisted "voice used for generation" pointing at a profile that
 * still exists.
 *
 * The id outlives the profile behind it: the voice can be deleted, the
 * database can be replaced by a reinstall, an import can mint a new id. A
 * stale id is sent to the backend on every generation, which answers with a
 * bare "Profile not found" — so swap it for a live profile as soon as the
 * list tells us it is gone.
 */
export function useKeepSelectedProfileValid() {
  const { data: profiles, isSuccess } = useProfiles();
  const selectedProfileId = useUIStore((state) => state.selectedProfileId);
  const setSelectedProfileId = useUIStore((state) => state.setSelectedProfileId);

  useEffect(() => {
    // Nothing selected is a valid state — the user may have cleared it on
    // purpose, and the generate box picks a voice again when it needs one.
    if (!isSuccess || !profiles || !selectedProfileId) return;
    if (profiles.some((profile) => profile.id === selectedProfileId)) return;
    setSelectedProfileId(profiles[0]?.id ?? null);
  }, [isSuccess, profiles, selectedProfileId, setSelectedProfileId]);
}

export function useProfileSamples(profileId: string) {
  return useQuery({
    queryKey: ['profiles', profileId, 'samples'],
    queryFn: () => apiClient.listProfileSamples(profileId),
    enabled: !!profileId,
  });
}

export function useAddSample() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      profileId,
      file,
      referenceText,
    }: {
      profileId: string;
      file: File;
      referenceText: string;
    }) => apiClient.addProfileSample(profileId, file, referenceText),
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({
        queryKey: ['profiles', variables.profileId, 'samples'],
      });
      queryClient.invalidateQueries({
        queryKey: ['profiles', variables.profileId],
      });
    },
  });
}

export function useDeleteSample() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (sampleId: string) => apiClient.deleteProfileSample(sampleId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['profiles'] });
    },
  });
}

export function useUpdateSample() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ sampleId, referenceText }: { sampleId: string; referenceText: string }) =>
      apiClient.updateProfileSample(sampleId, referenceText),
    onSuccess: (data) => {
      queryClient.invalidateQueries({
        queryKey: ['profiles', data.profile_id, 'samples'],
      });
      queryClient.invalidateQueries({
        queryKey: ['profiles', data.profile_id],
      });
      queryClient.invalidateQueries({ queryKey: ['profiles'] });
    },
  });
}

export function useExportProfile() {
  const platform = usePlatform();
  const { t } = useTranslation();
  const { toast } = useToast();

  return useMutation({
    mutationFn: async ({ id, name }: { id: string; name: string }) => {
      const blob = await apiClient.exportProfile(id);
      const filename = buildVoiceArchiveName(name);

      const saved = await platform.filesystem.saveFile(filename, blob, [
        {
          name: '豆芽儿·聆章 音色档案',
          extensions: ['zip'],
        },
      ]);

      return { filename, saved };
    },
    onSuccess: ({ filename, saved }) => {
      if (!saved) {
        toast({
          title: t('profiles.export.cancelledTitle'),
          description: t('profiles.export.cancelledDescription'),
        });
        return;
      }
      toast({
        title: t('profiles.export.successTitle'),
        description: t('profiles.export.successDescription', { filename }),
      });
    },
    onError: (error) => {
      toast({
        title: t('profiles.export.failedTitle'),
        description: error.message,
        variant: 'destructive',
      });
    },
  });
}

export function useImportProfile() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (file: File) => apiClient.importProfile(file),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['profiles'] });
    },
  });
}

export function useUploadAvatar() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ profileId, file }: { profileId: string; file: File }) =>
      apiClient.uploadAvatar(profileId, file),
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ['profiles'] });
      queryClient.invalidateQueries({
        queryKey: ['profiles', variables.profileId],
      });
    },
  });
}

export function useDeleteAvatar() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (profileId: string) => apiClient.deleteAvatar(profileId),
    onSuccess: (_, profileId) => {
      queryClient.invalidateQueries({ queryKey: ['profiles'] });
      queryClient.invalidateQueries({
        queryKey: ['profiles', profileId],
      });
    },
  });
}
