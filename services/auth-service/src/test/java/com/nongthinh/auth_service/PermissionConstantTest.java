package com.nongthinh.auth_service;

import com.nongthinh.auth_service.common.constant.AdminGroupConstant;
import com.nongthinh.auth_service.common.constant.PermissionConstant;
import com.nongthinh.auth_service.common.constant.RoleConstant;
import com.nongthinh.auth_service.domain.exception.BusinessException;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class PermissionConstantTest {
    @Test
    void onlySupportedAdministrativeGroupsReceiveTicketPermission() {
        for (String group : new String[]{AdminGroupConstant.SUPER_ADMIN, AdminGroupConstant.OPERATION}) {
            var roles = PermissionConstant.realmRolesForAdminGroup(group);
            assertTrue(roles.contains("ticket:manage"));
            assertTrue(roles.contains(RoleConstant.ROLE_ADMIN));
            assertTrue(roles.contains(group));
        }
        for (String nonGroup : new String[]{"ROLE_ADMIN", "ROLE_FARMER", "ROLE_BRAND"}) {
            assertThrows(BusinessException.class, () -> PermissionConstant.realmRolesForAdminGroup(nonGroup));
        }
        assertFalse(PermissionConstant.forAdminGroup(AdminGroupConstant.OPERATION).contains("admin:role:manage"));
    }
}
