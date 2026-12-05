import React, { useCallback, useId, useMemo, useRef, useState } from 'react';
import { Button, InlineLoading, InlineNotification, RadioButton, RadioButtonSkeleton, Search } from '@carbon/react';
import { getCoreTranslation } from '@openmrs/esm-translations';
import { useOnVisible } from '@openmrs/esm-react-utils';
import type { FHIRLocationResource } from '@openmrs/esm-emr-api';
import { ChevronDownIcon, ChevronRightIcon } from '../icons';
import { useLocationByUuid, useLocations } from './location-picker.resource';
import styles from './location-picker.module.scss';

interface LocationPickerProps {
  selectedLocationUuid?: string;
  defaultLocationUuid?: string;
  locationTag?: string;
  locationsPerRequest?: number;
  /** Location UUIDs listed first, in this order; unlisted locations follow. */
  locationOrder?: Array<string>;
  onChange: (locationUuid?: string) => void;
}

export function isDemoLocation(name: string = ''): boolean {
  const trimmed = name.trim();
  return (
    /^(site|ward)\b/i.test(trimmed) ||
    /^(الموقع|الجناح)\s+\d+/u.test(trimmed) ||
    /^الموقع\b/u.test(trimmed)
  );
}

export function compareLocations(
  a: FHIRLocationResource,
  b: FHIRLocationResource,
  locationOrder: Array<string> = [],
): number {
  const rank = (location: FHIRLocationResource) => {
    const index = locationOrder.indexOf(location?.resource?.id ?? '');
    return index === -1 ? locationOrder.length : index;
  };
  const rankDifference = rank(a) - rank(b);

  if (rankDifference !== 0) {
    return rankDifference;
  }

  const nameA = a?.resource?.name ?? '';
  const nameB = b?.resource?.name ?? '';
  const aIsDemo = isDemoLocation(nameA);
  const bIsDemo = isDemoLocation(nameB);

  if (aIsDemo !== bIsDemo) {
    return aIsDemo ? 1 : -1;
  }

  return nameA.localeCompare(nameB, undefined, { numeric: true, sensitivity: 'base' });
}

export interface LocationGroup {
  location: FHIRLocationResource;
  children: Array<FHIRLocationResource>;
}

export function parentLocationId(location: FHIRLocationResource): string | undefined {
  const reference = location?.resource?.partOf?.reference;
  return reference?.startsWith('Location/') ? reference.slice('Location/'.length) : undefined;
}

/**
 * Nests each location under its highest listed ancestor. A location whose parent is not
 * in the list stays top-level, so a flat list of unrelated locations is unchanged.
 * Input order is preserved at both levels.
 */
export function groupLocationsByParent(locations: Array<FHIRLocationResource>): Array<LocationGroup> {
  const byId = new Map(locations.map((location) => [location.resource.id, location]));
  const listedParent = (location: FHIRLocationResource) => {
    const parentId = parentLocationId(location);
    return parentId ? byId.get(parentId) : undefined;
  };
  const rootId = (location: FHIRLocationResource) => {
    let current = location;
    const seen = new Set<string>([current.resource.id]);
    let parent = listedParent(current);
    while (parent && !seen.has(parent.resource.id)) {
      seen.add(parent.resource.id);
      current = parent;
      parent = listedParent(current);
    }
    // A parent cycle has no top; keep its members top-level rather than hiding them.
    return parent ? location.resource.id : current.resource.id;
  };

  const groups = new Map<string, LocationGroup>();
  const childrenOf = new Map<string, Array<FHIRLocationResource>>();
  locations.forEach((location) => {
    const root = rootId(location);
    if (root === location.resource.id) {
      groups.set(root, { location, children: [] });
    } else {
      childrenOf.set(root, [...(childrenOf.get(root) ?? []), location]);
    }
  });
  childrenOf.forEach((children, root) => groups.get(root)?.children.push(...children));
  return [...groups.values()];
}

export const LocationPicker: React.FC<LocationPickerProps> = ({
  selectedLocationUuid,
  defaultLocationUuid,
  locationTag,
  locationsPerRequest = 100,
  locationOrder,
  onChange,
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>({});
  const searchId = useId();
  // Localized names of every listed location, kept from the unfiltered list so search
  // results can name their parent; the FHIR partOf reference carries no localized name.
  const locationNames = useRef(new Map<string, string>());

  const { location: defaultLocation } = useLocationByUuid(defaultLocationUuid);

  const {
    locations: fetchedLocations,
    isLoading,
    hasMore,
    loadingNewData,
    error,
    setPage,
  } = useLocations(locationTag, locationsPerRequest, searchTerm);

  const locations = useMemo(() => {
    const byConfiguredOrder = (a: FHIRLocationResource, b: FHIRLocationResource) =>
      compareLocations(a, b, locationOrder);
    let list = fetchedLocations ? [...fetchedLocations] : [];
    if (defaultLocation && !searchTerm && defaultLocationUuid) {
      const filtered = list.filter(({ resource }) => resource?.id !== defaultLocationUuid);
      const sortedRest = filtered.sort(byConfiguredOrder);
      return [defaultLocation, ...sortedRest];
    }
    return list.sort(byConfiguredOrder);
  }, [defaultLocation, fetchedLocations, defaultLocationUuid, searchTerm, locationOrder]);

  const groups = useMemo(() => {
    if (searchTerm) {
      return locations.map((location) => ({ location, children: [] }));
    }
    locations.forEach(({ resource }) => locationNames.current.set(resource.id, resource.name));
    const grouped = groupLocationsByParent(locations);
    const defaultGroupIndex = grouped.findIndex(({ children }) =>
      children.some(({ resource }) => resource.id === defaultLocationUuid),
    );
    if (defaultGroupIndex > 0) {
      grouped.unshift(...grouped.splice(defaultGroupIndex, 1));
    }
    return grouped;
  }, [locations, searchTerm, defaultLocationUuid]);

  const isGroupOpen = useCallback(
    ({ location, children }: LocationGroup) =>
      openGroups[location.resource.id] ??
      children.some(({ resource }) => [selectedLocationUuid, defaultLocationUuid].includes(resource.id)),
    [openGroups, selectedLocationUuid, defaultLocationUuid],
  );

  const handleSearchChange = useCallback(
    (searchQuery: string) => {
      onChange();
      setSearchTerm(searchQuery.trim());
    },
    [onChange],
  );

  const loadMore = useCallback(() => {
    if (loadingNewData || !hasMore) {
      return;
    }
    setPage((page) => page + 1);
  }, [loadingNewData, hasMore, setPage]);

  const loadingIconRef = useOnVisible(loadMore);

  const visibleLocationIds = groups.flatMap((group) => [
    group.location.resource.id,
    ...(isGroupOpen(group) ? group.children.map(({ resource }) => resource.id) : []),
  ]);
  const infiniteScrollTriggerId = hasMore
    ? visibleLocationIds[Math.max(0, Math.floor(visibleLocationIds.length - locationsPerRequest / 2))]
    : undefined;

  const renderRadio = (entry: FHIRLocationResource, parentName?: string) => (
    <RadioButton
      checked={entry.resource.id === selectedLocationUuid}
      className={styles.locationRadioButton}
      id={entry.resource.id}
      key={entry.resource.id}
      labelText={
        <span ref={entry.resource.id === infiniteScrollTriggerId ? loadingIconRef : null}>
          {entry.resource.name}
          {parentName && <span className={styles.parentName}> · {parentName}</span>}
        </span>
      }
      name="loginLocations"
      onChange={(value) => onChange(value?.toString())}
      value={entry.resource.id}
    />
  );

  return (
    <>
      <Search
        aria-describedby={error ? `${searchId}-error` : undefined}
        labelText={getCoreTranslation('searchForLocation')}
        id={searchId}
        placeholder={getCoreTranslation('searchForLocation')}
        onChange={(event) => handleSearchChange(event.target.value)}
        size="lg"
      />
      {error && (
        <div className={styles.errorNotification} id={`${searchId}-error`}>
          <InlineNotification
            kind="error"
            subtitle={getCoreTranslation(
              'errorLoadingLoginLocations',
              'Unable to load login locations. Please try again or contact support if the problem persists.',
            )}
            title={getCoreTranslation('error', 'Error')}
          />
        </div>
      )}
      <div className={styles.searchResults}>
        {isLoading ? (
          <div className={styles.loadingContainer}>
            {Array.from({ length: 5 }).map((_, index) => (
              <RadioButtonSkeleton key={index} className={styles.radioButtonSkeleton} role="progressbar" />
            ))}
          </div>
        ) : (
          <>
            <div className={styles.locationResultsContainer}>
              {locations.length > 0 ? (
                <div className={styles.locationList} role="radiogroup">
                  {groups.map((group) => {
                    const { location, children } = group;
                    const id = location.resource.id;
                    const isOpen = isGroupOpen(group);
                    const childListId = `${searchId}-${id}-children`;
                    const parentId = searchTerm ? parentLocationId(location) : undefined;
                    const parentName = parentId ? locationNames.current.get(parentId) : undefined;
                    return (
                      <div key={id}>
                        <div className={styles.locationRow}>
                          {renderRadio(location, parentName)}
                          {children.length > 0 && (
                            <Button
                              aria-controls={childListId}
                              aria-expanded={isOpen}
                              className={styles.groupToggle}
                              hasIconOnly
                              iconDescription={`${getCoreTranslation(isOpen ? 'showLess' : 'showMore')}: ${location.resource.name}`}
                              kind="ghost"
                              onClick={() => setOpenGroups((open) => ({ ...open, [id]: !isOpen }))}
                              renderIcon={isOpen ? ChevronDownIcon : ChevronRightIcon}
                              size="sm"
                              tooltipPosition="left"
                            />
                          )}
                        </div>
                        {children.length > 0 && isOpen && (
                          <div className={styles.childLocations} id={childListId}>
                            {children.map((child) => renderRadio(child))}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div className={styles.emptyState}>
                  <p className={styles.locationNotFound}>{getCoreTranslation('noResultsToDisplay')}</p>
                </div>
              )}
            </div>
            {loadingNewData && (
              <div className={styles.loadingIcon}>
                <InlineLoading description={getCoreTranslation('loading')} />
              </div>
            )}
          </>
        )}
      </div>
    </>
  );
};
