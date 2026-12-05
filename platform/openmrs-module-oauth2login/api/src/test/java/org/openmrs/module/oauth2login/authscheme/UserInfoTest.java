package org.openmrs.module.oauth2login.authscheme;

import static org.hamcrest.collection.IsCollectionWithSize.hasSize;
import static org.hamcrest.collection.IsEmptyCollection.empty;
import static org.hamcrest.collection.IsIterableContainingInAnyOrder.containsInAnyOrder;
import static org.openmrs.module.oauth2login.authscheme.UserInfo.PROP_ROLES;
import static org.openmrs.module.oauth2login.authscheme.UserInfo.PROP_PROVIDER_ROLE_UUID;
import static org.openmrs.module.oauth2login.authscheme.UserInfo.PROP_PRIMARY_SPECIALITY;
import static org.openmrs.module.oauth2login.authscheme.UserInfo.PROP_ADDITIONAL_SPECIALITIES;

import java.util.List;
import java.util.Properties;

import org.junit.Assert;
import org.junit.Test;

public class UserInfoTest {
	
	private UserInfo userInfo;
	
	private Properties oauth2Props = new Properties();
	
	@Test
	public void getRoleNames_shouldParseAndTrimRoleNamesWhenMappingIsDefined() throws Exception {
		// setup
		oauth2Props.setProperty(PROP_ROLES, "roles");
		userInfo = new UserInfo(oauth2Props, "{\"roles\": [\"Nurse\", \"Doctor\"]}");
		
		// replay
		List<String> roleNames = userInfo.getRoleNames();
		
		// verify
		Assert.assertThat(roleNames, hasSize(2));
		Assert.assertThat(roleNames, containsInAnyOrder("Nurse", "Doctor"));
	}
	
	@Test
	public void getRoleNames_shouldParseToNullWhenMappingIsNotDefined() {
		// setup
		oauth2Props = new Properties();
		userInfo = new UserInfo(oauth2Props, "{\"roles\": [\"Nurse\", \"Doctor\"]}");
		
		// replay
		List<String> roleNames = userInfo.getRoleNames();
		
		// verify
		Assert.assertNull(roleNames);
	}
	
	@Test
	public void getRoleNames_shouldParseToEmptyRoleNamesWhenNoneInUserInfo() {
		// setup
		oauth2Props.setProperty(PROP_ROLES, "roles");
		userInfo = new UserInfo(oauth2Props, "{}");
		
		// replay
		List<String> roleNames = userInfo.getRoleNames();
		
		// verify
		Assert.assertThat(roleNames, empty());
	}
	
	@Test
	public void getProviderRoleUuid_shouldReturnTheSingleCanonicalClaim() {
		oauth2Props.setProperty(PROP_PROVIDER_ROLE_UUID, "provider_role_uuid");
		userInfo = new UserInfo(oauth2Props, "{\"provider_role_uuid\":\"7d68b81d-aa2f-5fd6-a24b-d1dca6a64ac9\"}");
		
		Assert.assertEquals("7d68b81d-aa2f-5fd6-a24b-d1dca6a64ac9", userInfo.getProviderRoleUuid());
	}
	
	@Test(expected = IllegalArgumentException.class)
	public void getProviderRoleUuid_shouldRejectAMultivaluedClaim() {
		oauth2Props.setProperty(PROP_PROVIDER_ROLE_UUID, "provider_role_uuid");
		userInfo = new UserInfo(oauth2Props, "{\"provider_role_uuid\":[\"7d68b81d-aa2f-5fd6-a24b-d1dca6a64ac9\",\"other\"]}");
		
		userInfo.getProviderRoleUuid();
	}

	@Test
	public void clinicalSpecialities_shouldParseNativeUuidClaims() {
		oauth2Props.setProperty(PROP_PRIMARY_SPECIALITY, "primary_speciality");
		oauth2Props.setProperty(PROP_ADDITIONAL_SPECIALITIES, "additional_specialities");
		userInfo = new UserInfo(oauth2Props, "{\"primary_speciality\":\"e2b09906-2ab8-55df-a51d-dfa51fbc2bb5\","
		        + "\"additional_specialities\":[\"d7f372e2-e9e2-544c-8ca8-15506e71b48a\"]}");

		Assert.assertEquals("e2b09906-2ab8-55df-a51d-dfa51fbc2bb5", userInfo.getPrimarySpeciality());
		Assert.assertEquals("d7f372e2-e9e2-544c-8ca8-15506e71b48a", userInfo.getAdditionalSpecialities().get(0));
	}

	@Test(expected = IllegalArgumentException.class)
	public void additionalSpecialities_shouldRejectAScalarClaim() {
		oauth2Props.setProperty(PROP_ADDITIONAL_SPECIALITIES, "additional_specialities");
		userInfo = new UserInfo(oauth2Props, "{\"additional_specialities\":\"d7f372e2-e9e2-544c-8ca8-15506e71b48a\"}");
		userInfo.getAdditionalSpecialities();
	}
}
