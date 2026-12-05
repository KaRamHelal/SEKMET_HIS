import {
  type FetchResponse,
  openmrsFetch,
  type OpenmrsResource,
  reportError,
  restBaseUrl,
  showSnackbar,
} from '@openmrs/esm-framework';
import { useEffect, useMemo } from 'react';
import useSWRImmutable from 'swr/immutable';
import type { Concept } from './types';

type ConceptResult = FetchResponse<Concept>;
type ConceptResults = FetchResponse<{ results: Array<Concept> }>;

function openmrsFetchMultipleConcepts(urls: Array<string>) {
  // SWR has an RFC for `useSWRList`:
  // https://github.com/vercel/swr/discussions/1988
  // If that ever is implemented we should switch to using that.
  return Promise.all(urls.map((url) => openmrsFetch<{ results: Array<Concept> }>(url)));
}

function useOrderableConceptSWR(
  searchTerm: string,
  orderableConceptSets?: Array<string>,
  orderableConceptClasses?: Array<string>,
) {
  const trimmedSearchTerm = searchTerm.trim();
  const urls = orderableConceptSets?.length
    ? orderableConceptSets.map(
        (conceptSet) =>
          `${restBaseUrl}/concept/${conceptSet}?v=custom:(display,names:(display),uuid,setMembers:(display,uuid,names:(display),setMembers:(display,uuid,names:(display))))`,
      )
    : trimmedSearchTerm && orderableConceptClasses?.length
      ? orderableConceptClasses.map(
          (conceptClass) =>
            `${restBaseUrl}/concept?name=${encodeURIComponent(trimmedSearchTerm)}&class=${encodeURIComponent(conceptClass)}&searchType=fuzzy&limit=50&v=custom:(display,names:(display),uuid)`,
        )
      : null;
  const { data, isLoading, error } = useSWRImmutable<Array<ConceptResult> | Array<ConceptResults>, Error>(
    urls,
    openmrsFetchMultipleConcepts,
  );

  useEffect(() => {
    if (error) {
      reportError(error);
    }
  });

  const results = useMemo(() => {
    if (isLoading || error) return null;

    if (orderableConceptSets?.length) {
      const concepts = (data as Array<ConceptResult>)?.flatMap((d) => d.data.setMembers);
      if (searchTerm) {
        return concepts?.filter((concept) =>
          concept.names.some((name) => name.display.toLocaleLowerCase().includes(searchTerm.toLocaleLowerCase())),
        );
      }
      return concepts;
    } else {
      return (data as Array<ConceptResults>)?.flatMap((d) => d.data.results) ?? ([] as Concept[]);
    }
  }, [isLoading, error, orderableConceptSets, data, searchTerm]);

  return {
    data: results,
    isLoading,
    error,
  };
}

export type OrderableConcept = OpenmrsResource;

export function useOrderableConceptSets(
  searchTerm: string,
  orderableConcepts: Array<string>,
  orderableConceptClasses: Array<string> = [],
) {
  const { data, isLoading, error } = useOrderableConceptSWR(
    searchTerm,
    orderableConcepts,
    orderableConceptClasses,
  );

  useEffect(() => {
    if (error) {
      reportError(error);
    }
  }, [error]);

  const concepts: Array<OrderableConcept> = useMemo(
    () =>
      data
        ?.sort((testConcept1, testConcept2) => testConcept1.display.localeCompare(testConcept2.display))
        ?.filter((item, pos, array) => !pos || array[pos - 1].uuid !== item.uuid),
    [data],
  );

  return {
    concepts,
    isLoading: isLoading,
    error: error,
  };
}
