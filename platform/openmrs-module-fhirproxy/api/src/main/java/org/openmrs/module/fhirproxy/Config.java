package org.openmrs.module.fhirproxy;

import java.util.List;

import lombok.Getter;

public class Config {
	
	@Getter
	private boolean externalApiEnabled;
	
	@Getter
	private String baseUrl;
	
	@Getter
	private String username;
	
	@Getter
	private String password;
	
	@Getter
	private List<String> chargeItemPrivileges;
	
	@Getter
	private List<String> inventoryItemPrivileges;
	
	@Getter
	private List<String> invoicePrivileges;
	
	@Getter
	private int connectTimeoutMillis;
	
	@Getter
	private int requestTimeoutMillis;
	
	@Getter
	private int maxConcurrentRequests;
	
	@Getter
	private int requestsPerMinute;
	
	@Getter
	private int requestBurst;
	
	public Config(boolean externalApiEnabled, String baseUrl, String username, String password,
	    List<String> chargeItemPrivileges, List<String> inventoryItemPrivileges, List<String> invoicePrivileges,
	    int connectTimeoutMillis, int requestTimeoutMillis, int maxConcurrentRequests, int requestsPerMinute,
	    int requestBurst) {
		this.externalApiEnabled = externalApiEnabled;
		this.baseUrl = baseUrl;
		this.username = username;
		this.password = password;
		this.chargeItemPrivileges = chargeItemPrivileges;
		this.inventoryItemPrivileges = inventoryItemPrivileges;
		this.invoicePrivileges = invoicePrivileges;
		this.connectTimeoutMillis = connectTimeoutMillis;
		this.requestTimeoutMillis = requestTimeoutMillis;
		this.maxConcurrentRequests = maxConcurrentRequests;
		this.requestsPerMinute = requestsPerMinute;
		this.requestBurst = requestBurst;
	}
	
}
