package org.openmrs.module.idgen;

import org.hibernate.cfg.Environment;
import org.junit.After;
import org.junit.Before;
import org.openmrs.test.BaseModuleContextSensitiveTest;
import org.springframework.test.context.transaction.TestTransaction;

import java.util.Properties;

/**
 * Base class that can be used for an common functionality or modifications to the standard base module context sensitive test
 */
public abstract class IdgenBaseTest extends BaseModuleContextSensitiveTest {

    @Before
    public void setupActivator() {
        new IdgenModuleActivator().started();
    }

    @After
    public void deleteCommittedData() {
        if (dataCommitted) {
            deleteAllData();
            dataCommitted = false;
        }
    }

    @Override
    public Properties getRuntimeProperties() {
        Properties props = super.getRuntimeProperties();
        String url = props.getProperty(Environment.URL);
        if (url.contains("jdbc:h2:") && !url.toLowerCase().contains(";mvcc=true")) {
            props.setProperty(Environment.URL, url + ";mvcc=true");
        }
        return props;
    }

    private static boolean dataCommitted;

    /**
     * Identifier generation commits in its own REQUIRES_NEW transaction, so it must see, and update without
     * waiting on the test's locks, a committed dataset. The module POM runs each test class in its own JVM, and
     * subclasses delete the committed data after the test.
     */
    public static void commitTestData() {
        dataCommitted = true;
        TestTransaction.flagForCommit();
        TestTransaction.end();
        TestTransaction.start();
    }
}
