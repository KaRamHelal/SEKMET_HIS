/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.handlers.odoo;

import static java.util.Arrays.asList;

import com.ozonehis.eip.odoo.openmrs.Constants;
import com.ozonehis.eip.odoo.openmrs.client.OdooClient;
import java.util.HashMap;
import java.util.Map;
import lombok.Setter;
import lombok.extern.slf4j.Slf4j;
import org.openmrs.eip.EIPException;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Slf4j
@Setter
@Component
public class CountryStateHandler {

    // Native Egyptian governorate labels to the existing Odoo res.country.state
    // codes. Odoo still has the old Helwan/6 October rows; the current 27
    // governorates deliberately do not select either historical row.
    private static final Map<String, String> EGYPT_STATE_CODES = new HashMap<>();
    static {
        EGYPT_STATE_CODES.put("الاسكندرية", "ALX");
        EGYPT_STATE_CODES.put("أسيوط", "AST");
        EGYPT_STATE_CODES.put("أسوان", "ASN");
        EGYPT_STATE_CODES.put("البحيرة", "BH");
        EGYPT_STATE_CODES.put("بنى سويف", "BNS");
        EGYPT_STATE_CODES.put("القاهرة", "C");
        EGYPT_STATE_CODES.put("الدقهلية", "DK");
        EGYPT_STATE_CODES.put("دمياط", "DT");
        EGYPT_STATE_CODES.put("الفيوم", "FYM");
        EGYPT_STATE_CODES.put("الغربية", "GH");
        EGYPT_STATE_CODES.put("الجيزة", "GZ");
        EGYPT_STATE_CODES.put("الإسماعيلية", "IS");
        EGYPT_STATE_CODES.put("كفر الشيخ", "KFS");
        EGYPT_STATE_CODES.put("القليوبية", "KB");
        EGYPT_STATE_CODES.put("مدينة الأقصر", "LX");
        EGYPT_STATE_CODES.put("مطروح", "MT");
        EGYPT_STATE_CODES.put("المنيا", "MN");
        EGYPT_STATE_CODES.put("المنوفية", "MNF");
        EGYPT_STATE_CODES.put("الوادى الجديد", "WAD");
        EGYPT_STATE_CODES.put("شمال سيناء", "SIN");
        EGYPT_STATE_CODES.put("بورسعيد", "PTS");
        EGYPT_STATE_CODES.put("قنا", "KN");
        EGYPT_STATE_CODES.put("البحر الأحمر", "BA");
        EGYPT_STATE_CODES.put("الشرقية", "SHR");
        EGYPT_STATE_CODES.put("جنوب سيناء", "JS");
        EGYPT_STATE_CODES.put("السويس", "SUZ");
        EGYPT_STATE_CODES.put("سوهاج", "SHG");
    }

    @Autowired
    private OdooClient odooClient;

    public Integer getStateId(String stateName, Integer countryId) {
        String egyptCode = EGYPT_STATE_CODES.get(stateName);
        if (egyptCode != null && countryId == null) {
            return null;
        }
        Object[] records = egyptCode == null
                ? odooClient.search(Constants.COUNTRY_STATE_MODEL, asList("name", "=", stateName))
                : odooClient.searchEgyptianState(egyptCode, countryId);
        if (records.length > 1) {
            throw new EIPException(
                    String.format("Found %s states in odoo matching name: %s", records.length, stateName));
        } else if (records.length == 0) {
            log.warn("No state found in odoo matching name: {}", stateName);
            return null;
        }
        return (Integer) records[0];
    }
}
