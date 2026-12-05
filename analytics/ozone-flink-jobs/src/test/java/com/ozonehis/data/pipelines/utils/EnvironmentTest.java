package com.ozonehis.data.pipelines.utils;

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.Test;

class EnvironmentTest {

    @Test
    void preservesExplicitFilesystemStateUri() {
        assertEquals("file:///tmp/flink", Environment.resolveStateRoot("file:///tmp/flink/"));
    }

    @Test
    void convertsLegacyBucketNameToS3Uri() {
        assertEquals("s3://flink-state", Environment.resolveStateRoot("flink-state/"));
    }
}
