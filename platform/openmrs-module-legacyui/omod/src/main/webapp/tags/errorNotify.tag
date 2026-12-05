<%@ include file="/WEB-INF/view/module/legacyui/template/include.jsp" %>

<%@ attribute name="errors" required="true" type="org.springframework.validation.Errors" %>

<div class="error"><openmrs:message code="fix.error"/></div>
<div class="error">
    <c:forEach items="${errors.allErrors}" var="error">
        <openmrs:message code="${error.code}" text="${error.code}" arguments="${error.arguments}"/><br/>
    </c:forEach>
</div>
<br />
