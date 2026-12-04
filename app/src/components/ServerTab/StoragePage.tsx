import { Eraser, HardDrive, Loader2, RefreshCw } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog';
import { Button } from '@/components/ui/button';
import { useToast } from '@/components/ui/use-toast';
import { apiClient } from '@/lib/api/client';
import type { CacheItem, CacheUsageResponse } from '@/lib/api/types';
import { formatModelSize } from '@/lib/utils/modelSize';
import { SettingRow, SettingSection } from './SettingRow';
import { SideCard, SettingsPage } from './SettingsPage';

export function StoragePage() {
  const { t } = useTranslation();
  const { toast } = useToast();
  const [usage, setUsage] = useState<CacheUsageResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [cleaning, setCleaning] = useState(false);
  const [confirming, setConfirming] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setUsage(await apiClient.getCacheUsage());
    } catch (error) {
      console.error('Failed to read the cache usage:', error);
      toast({
        title: t('settings.storage.loadFailed'),
        variant: 'destructive',
      });
    } finally {
      setLoading(false);
    }
  }, [t, toast]);

  useEffect(() => {
    void load();
  }, [load]);

  const clean = useCallback(async () => {
    setCleaning(true);
    try {
      const result = await apiClient.cleanCache();
      toast({
        title: t('settings.storage.cleanedTitle'),
        description: t('settings.storage.cleanedDescription', {
          size: formatModelSize(result.freed_mb),
        }),
      });
      await load();
    } catch (error) {
      console.error('Failed to clean the cache:', error);
      toast({
        title: t('settings.storage.cleanFailed'),
        variant: 'destructive',
      });
    } finally {
      setCleaning(false);
      setConfirming(false);
    }
  }, [t, toast, load]);

  const items = usage?.items ?? [];
  const totalMb = usage?.total_mb ?? 0;

  return (
    <SettingsPage aside={<StorageAside usage={usage} />}>
      <div className="space-y-8">
        <SettingSection
          title={t('settings.storage.title')}
          description={t('settings.storage.description')}
        >
          <SettingRow
            title={t('settings.storage.reclaimable.title')}
            description={
              items.length > 0
                ? t('settings.storage.reclaimable.description', { count: items.length })
                : t('settings.storage.reclaimable.empty')
            }
            action={
              <div className="flex items-center gap-2">
                <span className="text-sm tabular-nums text-muted-foreground">
                  {formatModelSize(totalMb)}
                </span>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setConfirming(true)}
                  disabled={loading || cleaning || items.length === 0}
                >
                  {loading ? (
                    <Loader2 className="h-3.5 w-3.5 mr-1.5 animate-spin" />
                  ) : (
                    <Eraser className="h-3.5 w-3.5 mr-1.5" />
                  )}
                  {t('settings.storage.cleanButton')}
                </Button>
              </div>
            }
          >
            {items.length > 0 && (
              <ul className="rounded-lg border border-border/60 divide-y divide-border/60">
                {items.map((item) => (
                  <CacheItemRow key={`${item.category}-${item.path}`} item={item} />
                ))}
              </ul>
            )}
          </SettingRow>

          <SettingRow
            title={t('settings.storage.refresh.title')}
            description={t('settings.storage.refresh.description')}
            action={
              <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
                <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${loading ? 'animate-spin' : ''}`} />
                {t('settings.storage.refresh.button')}
              </Button>
            }
          />
        </SettingSection>

        <AlertDialog open={confirming} onOpenChange={setConfirming}>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>{t('settings.storage.confirm.title')}</AlertDialogTitle>
              <AlertDialogDescription>
                {t('settings.storage.confirm.description', { size: formatModelSize(totalMb) })}
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel disabled={cleaning}>{t('common.cancel')}</AlertDialogCancel>
              <AlertDialogAction onClick={() => void clean()} disabled={cleaning}>
                {cleaning ? t('settings.storage.cleaning') : t('settings.storage.confirm.action')}
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </div>
    </SettingsPage>
  );
}

/**
 * Where the space went.
 *
 * The list below names every file; this answers the question that comes
 * first — which kind of leftovers is taking the room.
 */
function StorageAside({ usage }: { usage: CacheUsageResponse | null }) {
  const { t } = useTranslation();
  const items = usage?.items ?? [];

  const byCategory = new Map<string, number>();
  for (const item of items) {
    byCategory.set(item.category, (byCategory.get(item.category) ?? 0) + item.size_mb);
  }
  const groups = [...byCategory.entries()].sort((a, b) => b[1] - a[1]);
  const largest = groups[0]?.[1] ?? 0;

  return (
    <SideCard title={t('settings.storage.aside.title')}>
      {groups.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t('settings.storage.aside.empty')}</p>
      ) : (
        <>
          <div className="space-y-3">
            {groups.map(([category, sizeMb]) => (
              <div key={category}>
                <div className="flex items-baseline justify-between gap-3 text-sm">
                  <span className="truncate">{t(`settings.storage.categories.${category}`)}</span>
                  <span className="shrink-0 tabular-nums text-muted-foreground">
                    {formatModelSize(sizeMb)}
                  </span>
                </div>
                <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-muted">
                  <div
                    className="h-full rounded-full bg-accent"
                    style={{ width: `${Math.max(4, (sizeMb / largest) * 100)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
          <div className="mt-4 flex items-baseline justify-between gap-3 border-t border-border/60 pt-3 text-sm">
            <span className="text-muted-foreground">{t('settings.storage.aside.total')}</span>
            <span className="font-medium tabular-nums">{formatModelSize(usage?.total_mb ?? 0)}</span>
          </div>
        </>
      )}
    </SideCard>
  );
}

function CacheItemRow({ item }: { item: CacheItem }) {
  const { t } = useTranslation();
  const category = t(`settings.storage.categories.${item.category}`);

  return (
    <li className="flex items-center gap-3 px-3 py-2.5">
      <HardDrive className="h-4 w-4 shrink-0 text-muted-foreground" />
      <div className="min-w-0 flex-1">
        <div className="text-sm truncate">{item.name}</div>
        <div className="text-xs text-muted-foreground truncate">{category}</div>
      </div>
      <span className="shrink-0 text-sm tabular-nums text-muted-foreground">
        {formatModelSize(item.size_mb)}
      </span>
    </li>
  );
}
