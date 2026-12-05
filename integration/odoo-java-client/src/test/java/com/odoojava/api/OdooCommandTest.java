package com.odoojava.api;

import org.apache.xmlrpc.XmlRpcException;
import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.ErrorCollector;

import static org.hamcrest.CoreMatchers.is;
import static org.hamcrest.CoreMatchers.sameInstance;

public class OdooCommandTest {

    private static final XmlRpcException XML_RPC_EXCEPTION = new XmlRpcException("failed");

    @Rule
    public ErrorCollector errors = new ErrorCollector();

    @Test
    public void should_return_failed_response_if_exception() throws Exception {
        String unusedHost = null;
        int unusedPort = 0;
        String unusedDatabaseName = null;
        String unusedUserName = null;
        String unusedPassword = null;
        Session session = new Session(unusedHost, unusedPort, unusedDatabaseName, unusedUserName, unusedPassword) {
            @Override
            public Object executeCommand(String objectName, String commandName, Object[] parameters)
                    throws XmlRpcException {
                throw XML_RPC_EXCEPTION;
            }
        };
        OdooCommand command = new OdooCommand(session);

        Response response = command.callObjectFunction(null, null, null);
        errors.checkThat("Is successful", response.isSuccessful(), is(false));
        errors.checkThat("Error cause", response.getErrorCause(), sameInstance((Throwable) XML_RPC_EXCEPTION));
    }

    /**
     * Test of getFields method, of class OdooCommand.
     */
    @Test
    public void testGetFields() throws Exception {
        // System.out.println("getFields");
        // String objectName = "";
        // String[] filterFields = null;
        // OdooCommand instance = null;
        // Map<String, Object> expResult = null;
        // Map<String, Object> result = instance.getFields(objectName, filterFields);
        // assertEquals(expResult, result);
        // // TODO review the generated test code and remove the default call to fail.
        // fail("The test case is a prototype.");
    }

    /**
     * Test of readObject method, of class OdooCommand.
     */
    @Test
    public void testReadObject() throws Exception {
        final Object[][] capturedParameters = new Object[1][];
        Session session = new Session(null, 0, null, null, null) {
            @Override
            public Version getServerVersion() {
                return new Version("17.0");
            }

            @Override
            public Object executeCommandWithContext(String objectName, String commandName, Object[] parameters) {
                capturedParameters[0] = parameters;
                return new Object[0];
            }
        };
        Object[] ids = new Object[] { 14 };
        String[] fields = new String[] { "currency_id", "invoice_line_ids" };

        new OdooCommand(session).readObject("account.move", ids, fields);

        Object[] parameters = capturedParameters[0];
        Object actualIds = parameters != null && parameters.length > 0 ? parameters[0] : null;
        Object actualFields = parameters != null && parameters.length > 1 ? parameters[1] : null;
        Object loadMode = parameters != null && parameters.length > 2 ? parameters[2] : null;
        errors.checkThat("Odoo 17 read argument count", parameters == null ? -1 : parameters.length, is(3));
        errors.checkThat("record ids", actualIds, sameInstance((Object) ids));
        errors.checkThat("requested fields", actualFields, sameInstance((Object) fields));
        errors.checkThat("many-to-one display load mode", loadMode, is((Object) "_classic_read"));
    }

    /**
     * Test of writeObject method, of class OdooCommand.
     */
    @Test
    public void testWriteObject() throws Exception {
        // System.out.println("writeObject");
        // String objectName = "";
        // int id = 0;
        // Map<String, Object> valueList = null;
        // OdooCommand instance = null;
        // boolean expResult = false;
        // boolean result = ((Boolean) ((Object[]) ((Object[]) instance.writeObject(objectName, id, valueList))[0])[0])
        //         .booleanValue();

        // assertEquals(expResult, result);
        // // TODO review the generated test code and remove the default call to fail.
        // fail("The test case is a prototype.");
    }

    /**
     * Test of importData method, of class OdooCommand.
     */
    @Test
    public void testImportData() throws Exception {
        // System.out.println("importData");
        // String objectName = "";
        // String[] fieldList = null;
        // Object[][] rows = null;
        // OdooCommand instance = null;
        // Object[] expResult = null;
        // Object[] result = instance.importData(objectName, fieldList, rows);
        // assertArrayEquals(expResult, result);
        // // TODO review the generated test code and remove the default call to fail.
        // fail("The test case is a prototype.");
    }

    /**
     * Test of load method, of class OdooCommand.
     */
    @Test
    public void testLoad() throws Exception {
        // System.out.println("load");
        // String objectName = "";
        // String[] fieldList = null;
        // Object[][] rows = null;
        // OdooCommand instance = null;
        // Map<String, Object> expResult = null;
        // Map<String, Object> result = instance.load(objectName, fieldList, rows);
        // assertEquals(expResult, result);
        // // TODO review the generated test code and remove the default call to fail.
        // fail("The test case is a prototype.");
    }

    /**
     * Test of nameGet method, of class OdooCommand.
     */
    @Test
    public void testNameGet() throws Exception {
        // System.out.println("nameGet");
        // String objectName = "";
        // Object[] ids = null;
        // OdooCommand instance = null;
        // Object[] expResult = null;
        // Object[] result = instance.nameGet(objectName, ids);
        // assertArrayEquals(expResult, result);
        // // TODO review the generated test code and remove the default call to fail.
        // fail("The test case is a prototype.");
    }

    /**
     * Test of unlinkObject method, of class OdooCommand.
     */
    @Test
    public void testUnlinkObject() throws Exception {
        // System.out.println("unlinkObject");
        // String objectName = "";
        // Object[] ids = null;
        // OdooCommand instance = null;
        // boolean expResult = false;
        // boolean result = instance.unlinkObject(objectName, ids);
        // assertEquals(expResult, result);
        // // TODO review the generated test code and remove the default call to fail.
        // fail("The test case is a prototype.");
    }

    /**
     * Test of createObject method, of class OdooCommand.
     */
    @Test
    public void testCreateObject() throws Exception {
        // System.out.println("createObject");
        // String objectName = "";
        // Map<String, Object> values = null;
        // OdooCommand instance = null;
        // Object expResult = null;
        // Object result = instance.createObject(objectName, values);
        // assertEquals(expResult, result);
        // // TODO review the generated test code and remove the default call to fail.
        // fail("The test case is a prototype.");
    }

    /**
     * Test of callObjectFunction method, of class OdooCommand.
     */
    @Test
    public void testCallObjectFunction() {
        // System.out.println("callObjectFunction");
        // String objectName = "";
        // String functionName = "";
        // Object[] parameters = null;
        // OdooCommand instance = null;
        // Response expResult = null;
        // Response result = instance.callObjectFunction(objectName, functionName, parameters);
        // assertEquals(expResult, result);
        // // TODO review the generated test code and remove the default call to fail.
        // fail("The test case is a prototype.");
    }

    /**
     * Test of executeWorkflow method, of class OdooCommand.
     */
    @Test
    public void testExecuteWorkflow() throws Exception {
        // System.out.println("executeWorkflow");
        // String objectName = "";
        // String signal = "";
        // int objectID = 0;
        // OdooCommand instance = null;
        // instance.executeWorkflow(objectName, signal, objectID);
        // // TODO review the generated test code and remove the default call to fail.
        // fail("The test case is a prototype.");
    }

}
