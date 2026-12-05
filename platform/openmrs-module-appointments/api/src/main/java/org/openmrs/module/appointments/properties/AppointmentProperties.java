package org.openmrs.module.appointments.properties;

import org.apache.commons.logging.Log;
import org.apache.commons.logging.LogFactory;
import org.openmrs.util.OpenmrsUtil;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.Properties;

public class AppointmentProperties {

    public static Properties properties;

    private static final Log log = LogFactory.getLog(AppointmentProperties.class);

    public static void load() {
        File propertyFile = new File(OpenmrsUtil.getApplicationDataDirectory(), "appointment.properties");
        properties = new Properties(System.getProperties());
        try (InputStream defaults = AppointmentProperties.class.getClassLoader()
                .getResourceAsStream("appointment.properties")) {
            if (defaults == null) {
                throw new IllegalStateException("Bundled appointment.properties is missing");
            }
            properties.load(defaults);
            if (propertyFile.exists()) {
                log.info(String.format("Reading appointment property overrides from: %s",
                    propertyFile.getAbsolutePath()));
                try (InputStream overrides = new FileInputStream(propertyFile)) {
                    properties.load(overrides);
                }
            }
        } catch (IOException e) {
            throw new RuntimeException(e);
        }
    }

    public static String getProperty(String key) {
        if (properties == null) {
            load();
        }
        return properties.getProperty(key);
    }

    public static void initalize(Properties props) {
        properties = props;
    }

    public static void setProperties(Properties properties) {
        AppointmentProperties.properties = properties;
    }
}
