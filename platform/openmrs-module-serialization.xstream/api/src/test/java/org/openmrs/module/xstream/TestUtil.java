/**
 * The contents of this file are subject to the OpenMRS Public License
 * Version 1.0 (the "License"); you may not use this file except in
 * compliance with the License. You may obtain a copy of the License at
 * http://license.openmrs.org
 *
 * Software distributed under the License is distributed on an "AS IS"
 * basis, WITHOUT WARRANTY OF ANY KIND, either express or implied. See the
 * License for the specific language governing rights and limitations
 * under the License.
 *
 * Copyright (C) OpenMRS, LLC.  All Rights Reserved.
 */
package org.openmrs.module.xstream;

import java.lang.reflect.Field;
import java.util.Collection;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

import junit.framework.Assert;

import org.apache.commons.io.IOUtils;
import org.junit.Ignore;
import org.openmrs.OpenmrsObject;
import org.openmrs.api.context.Context;
import org.openmrs.module.serialization.xstream.XStreamSerializer;
import org.openmrs.util.OpenmrsClassLoader;
import org.openmrs.util.Reflect;

/**
 * Utility methods used during unit testing
 *
 */
@Ignore
public class TestUtil {

	/**
	 * Tests deserialization of a given object.
	 * @param object the object to test
	 * @throws Exception
	 */
	public static void testDeserialize(Object object) throws Exception {
		String xml = Context.getSerializationService().serialize(object, XStreamSerializer.class);
		Object deserializedObject = Context.getSerializationService().deserialize(xml, object.getClass(),
			    XStreamSerializer.class);
		
		List<Field> fields = Reflect.getAllFields(object.getClass());
		for (Field field : fields) {
			Object expected = field.get(object);
			Object actual = field.get(deserializedObject);
			if (expected instanceof Collection && actual instanceof Collection) {
				// a Hibernate collection deserializes as a plain one, so compare the members by identity
				Assert.assertEquals(identities((Collection<?>) expected), identities((Collection<?>) actual));
			} else {
				Assert.assertEquals(expected, actual);
			}
		}
	}


	/**
	 * OpenMRS objects by uuid (their equals may compare Hibernate timestamps with plain dates), other
	 * elements as themselves.
	 */
	private static Set<Object> identities(Collection<?> members) {
		Set<Object> identities = new HashSet<Object>();
		for (Object member : members) {
			identities.add(member instanceof OpenmrsObject ? ((OpenmrsObject) member).getUuid() : member);
		}
		return identities;
	}

	/**
	 * Reads and returns the contents of the file with the specified name, assumes the file is on
	 * the classpath
	 *
	 * @param filename
	 * @return
	 * @throws Exception
	 */
	public static String getFileContents(String filename) throws Exception {
		return IOUtils.toString(OpenmrsClassLoader.getInstance().getResourceAsStream(filename), "UTF-8");
	}
}
