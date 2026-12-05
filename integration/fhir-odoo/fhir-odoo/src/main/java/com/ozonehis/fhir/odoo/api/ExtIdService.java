/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.api;

import static com.ozonehis.fhir.odoo.util.OdooUtils.get;
import static com.ozonehis.fhir.odoo.util.OdooUtils.relationId;

import com.odoojava.api.FilterCollection;
import com.odoojava.api.OdooApiException;
import com.odoojava.api.Row;
import com.ozonehis.fhir.odoo.OdooConstants;
import com.ozonehis.fhir.odoo.model.ExtId;
import java.util.Collection;
import java.util.Date;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.stream.Collectors;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;

@Slf4j
@Service
public class ExtIdService extends BaseOdooService<ExtId> implements OdooService<ExtId> {

    @Override
    protected String modelName() {
        return OdooConstants.MODEL_EXTERNAL_IDENTIFIER;
    }

    @Override
    protected String[] modelFields() {
        return new ExtId().fields();
    }

    @Override
    protected ExtId mapRowToResource(Row row) {
        ExtId extId = new ExtId();
        extId.setModel((String) row.get("model"));
        extId.setModule((String) row.get("module"));

        var resId = get(row, "res_id");
        if (resId != null) {
            extId.setResId((Integer) resId);
        }

        var noupdate = get(row, "noupdate");
        if (noupdate != null) {
            extId.setUpdatable((boolean) noupdate);
        }

        extId.setReference((String) row.get("reference"));
        extId.setCompleteName((String) row.get("complete_name"));
        extId.setName((String) row.get("name"));
        extId.setDisplayName((String) row.get("display_name"));

        var id = get(row, "id");
        if (id != null) {
            extId.setId((Integer) row.get("id"));
        }
        // Audit fields
        var createdOn = get(row, "create_date");
        if (createdOn != null) {
            extId.setCreatedOn((Date) createdOn);
        }
        var createdBy = get(row, "create_uid");
        if (createdBy != null) {
            extId.setCreatedBy(relationId(createdBy));
        }

        var lastUpdatedOn = get(row, "write_date");
        if (lastUpdatedOn != null) {
            extId.setLastUpdatedOn((Date) lastUpdatedOn);
        }

        var lastUpdatedBy = get(row, "write_uid");
        if (lastUpdatedBy != null) {
            extId.setLastUpdatedBy(relationId(lastUpdatedBy));
        }

        return extId;
    }

    /**
     * Gets an external identifier by name and model.
     *
     * @param name  the name
     * @param model the model
     * @return the external identifier
     */
    public Optional<ExtId> getByNameAndModel(String name, String model) {
        FilterCollection filters = new FilterCollection();
        try {
            filters.add("name", "=", name);
            filters.add("model", "=", model);
            Collection<ExtId> results = this.search(filters);
            if (results.size() > 1) {
                log.warn("Multiple External Identifiers found for name: {} and model: {} ", name, model);
            }

            return results.stream().findFirst();
        } catch (OdooApiException e) {
            throw new RuntimeException(e);
        }
    }

    public Collection<ExtId> getResIdsByNameAndModel(List<String> name, String model) {
        FilterCollection filters = new FilterCollection();
        try {
            name.forEach(n -> {
                try {
                    filters.add("name", "=", n);
                } catch (OdooApiException e) {
                    throw new RuntimeException(e);
                }
            });
            filters.add("model", "=", model);
            return this.search(filters);
        } catch (OdooApiException e) {
            throw new RuntimeException(e);
        }
    }

    /**
     * Gets an external identifier by resource id and model.
     *
     * @param resourceId the resource id
     * @param model      the model
     * @return the external identifier
     */
    public Optional<ExtId> getByResourceIdAndModel(int resourceId, String model) {
        FilterCollection filters = new FilterCollection();
        try {
            filters.add("res_id", "=", resourceId);
            filters.add("model", "=", model);
            Collection<ExtId> results = this.search(filters);
            if (results.size() > 1) {
                throw new RuntimeException(
                        "Multiple External Identifiers found for " + model + " with id " + resourceId);
            } else if (results.size() == 1) {
                return results.stream().findFirst();
            }

            return Optional.empty();
        } catch (OdooApiException e) {
            throw new RuntimeException(e);
        }
    }

    /**
     * Gets all external identifiers for the supplied resource ids in one Odoo query.
     *
     * @param resourceIds the Odoo resource ids
     * @param model the Odoo model name
     * @return external identifiers keyed by resource id
     */
    public Map<Integer, ExtId> getByResourceIdsAndModel(Collection<Integer> resourceIds, String model) {
        if (resourceIds == null || resourceIds.isEmpty()) {
            return Map.of();
        }

        Set<Integer> requestedIds = resourceIds.stream().collect(Collectors.toSet());
        if (requestedIds.contains(null)) {
            throw new IllegalArgumentException("External identifier resource ids must not contain null");
        }

        FilterCollection filters = new FilterCollection();
        try {
            filters.add("res_id", "in", requestedIds.toArray(new Integer[0]));
            filters.add("model", "=", model);
            Map<Integer, ExtId> results = new LinkedHashMap<>();
            for (ExtId extId : this.search(filters)) {
                if (!requestedIds.contains(extId.getResId()) || results.put(extId.getResId(), extId) != null) {
                    throw new RuntimeException(
                            "Multiple or unexpected External Identifiers found for " + model + " resources");
                }
            }
            return Map.copyOf(results);
        } catch (OdooApiException e) {
            throw new RuntimeException(e);
        }
    }

    /**
     * Creates a new external identifier in the Odoo instance for the resource matching the specified model and id.
     *
     * @return the generated database id of the created external identifier
     * @throws Exception
     * @model the model name
     * @resourceId the Odoo resource id
     * @externalId the external identifier
     */
    public int createExternalId(String model, int resourceId, String externalId) {
        if (log.isDebugEnabled()) {
            log.debug("Adding external identifier {} in Odoo for {} with id {}", externalId, model, resourceId);
        }

        int id = this.create(Map.of("model", model, "res_id", resourceId, "name", externalId));
        if (log.isDebugEnabled()) {
            log.debug("Successfully added external identifier, generated database id ", id);
        }

        return id;
    }
}
