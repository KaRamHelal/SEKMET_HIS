/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.initializer;

import org.openmrs.module.initializer.api.attributes.types.AttributeTypeCsvLineHandler;
import org.openmrs.module.initializer.api.attributes.types.AttributeTypeCsvLineHandlerImpl;
import org.openmrs.module.initializer.api.attributes.types.AttributeTypesProxyService;
import org.openmrs.module.initializer.api.attributes.types.AttributeTypesProxyServiceImpl;
import org.springframework.beans.factory.ListableBeanFactory;
import org.springframework.beans.factory.config.ConfigurableListableBeanFactory;
import org.springframework.beans.factory.support.BeanDefinitionRegistry;
import org.springframework.beans.factory.support.BeanDefinitionRegistryPostProcessor;
import org.springframework.beans.factory.support.RootBeanDefinition;

/**
 * The version-specific {@link AttributeTypesProxyService} and {@link AttributeTypeCsvLineHandler}
 * implementations live in the api-2.x modules, which the base API cannot depend on. When the test
 * context defines none (the base API's own tests), register the base implementations; the api-2.x
 * tests keep their own.
 */
public class BaseAttributeTypeBeansRegistrar implements BeanDefinitionRegistryPostProcessor {
	
	@Override
	public void postProcessBeanDefinitionRegistry(BeanDefinitionRegistry registry) {
		registerIfAbsent(registry, AttributeTypesProxyService.class, AttributeTypesProxyServiceImpl.class);
		registerIfAbsent(registry, AttributeTypeCsvLineHandler.class, AttributeTypeCsvLineHandlerImpl.class);
	}
	
	private static void registerIfAbsent(BeanDefinitionRegistry registry, Class<?> type, Class<?> baseImplementation) {
		if (((ListableBeanFactory) registry).getBeanNamesForType(type, true, false).length == 0) {
			registry.registerBeanDefinition(baseImplementation.getName(), new RootBeanDefinition(baseImplementation));
		}
	}
	
	@Override
	public void postProcessBeanFactory(ConfigurableListableBeanFactory beanFactory) {
	}
}
