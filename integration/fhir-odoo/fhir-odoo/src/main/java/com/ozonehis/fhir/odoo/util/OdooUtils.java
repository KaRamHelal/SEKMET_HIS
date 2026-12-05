/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.util;

import com.odoojava.api.Row;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Date;
import java.util.List;

@SuppressWarnings("unchecked")
public class OdooUtils {

    /**
     * Utility method to get a value from a Row or return a default value if the key is not present or the value is null.
     *
     * @param row the Row object
     * @param key the key to look up in the Row
     * @param defaultValue the default value to return if the key is not present or the value is null
     * @param <T> the type of the value
     * @return the value from the Row or the default value
     */
    public static <T> T getOrElse(Row row, String key, T defaultValue) {
        T value = (T) row.get(key);
        return value != null ? value : defaultValue;
    }

    /**
     * Utility method to get a value from a Row or return null if the key is not present or the value is null.
     *
     * @param row the Row object
     * @param key the key to look up in the Row
     * @param <T> the type of the value
     * @return the value from the Row or null
     */
    public static <T> T get(Row row, String key) {
        return (T) row.get(key);
    }

    public static BigDecimal decimal(Object value) {
        if (value == null || Boolean.FALSE.equals(value)) {
            return null;
        }
        if (value instanceof BigDecimal decimal) {
            return decimal;
        }
        if (value instanceof Number number) {
            return new BigDecimal(number.toString());
        }
        return new BigDecimal(value.toString());
    }

    public static Integer relationId(Object value) {
        if (value == null || Boolean.FALSE.equals(value)) {
            return null;
        }
        if (value instanceof Number number) {
            return number.intValue();
        }
        if (value instanceof Object[] values && values.length > 0 && values[0] instanceof Number number) {
            return number.intValue();
        }
        if (value instanceof List<?> values && !values.isEmpty() && values.get(0) instanceof Number number) {
            return number.intValue();
        }
        throw new IllegalArgumentException("SRX_ODOO_RELATION_ID_INVALID");
    }

    public static String relationName(Object value) {
        if (value instanceof Object[] values && values.length == 2 && values[1] instanceof String name) {
            return name;
        }
        if (value instanceof List<?> values && values.size() == 2 && values.get(1) instanceof String name) {
            return name;
        }
        throw new IllegalArgumentException("SRX_ODOO_RELATION_NAME_INVALID");
    }

    public static List<Integer> relationIds(Object value) {
        List<Integer> result = new ArrayList<>();
        if (value == null || Boolean.FALSE.equals(value)) {
            return result;
        }
        if (value instanceof Object[] values) {
            for (Object item : values) {
                Integer id = relationId(item);
                if (id != null) {
                    result.add(id);
                }
            }
            return result;
        }
        if (value instanceof Collection<?> values) {
            for (Object item : values) {
                Integer id = relationId(item);
                if (id != null) {
                    result.add(id);
                }
            }
            return result;
        }
        Integer id = relationId(value);
        if (id != null) {
            result.add(id);
        }
        return result;
    }

    public static String nullableString(Object value) {
        return value == null || Boolean.FALSE.equals(value) ? null : value.toString();
    }

    public static Date odooDate(Object value) {
        if (value == null || Boolean.FALSE.equals(value)) {
            return null;
        }
        if (value instanceof Date date) {
            return new Date(date.getTime());
        }
        if (value instanceof String text) {
            try {
                if (text.length() == 10) {
                    return Date.from(LocalDate.parse(text).atStartOfDay().toInstant(ZoneOffset.UTC));
                }
                return Date.from(LocalDateTime.parse(text, DateTimeFormatter.ofPattern("uuuu-MM-dd HH:mm:ss"))
                        .toInstant(ZoneOffset.UTC));
            } catch (java.time.DateTimeException error) {
                throw new IllegalArgumentException("SRX_ODOO_DATE_INVALID", error);
            }
        }
        throw new IllegalArgumentException("SRX_ODOO_DATE_INVALID");
    }
}
