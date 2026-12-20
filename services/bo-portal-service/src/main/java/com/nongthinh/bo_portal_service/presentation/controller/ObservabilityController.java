package com.nongthinh.bo_portal_service.presentation.controller;

import com.nongthinh.bo_portal_service.application.observability.ObservabilityService;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("observability")
public class ObservabilityController {
    private final ObservabilityService service;
    public ObservabilityController(ObservabilityService service) { this.service = service; }
    @GetMapping("summary")
    @PreAuthorize("hasAuthority('ROLE_ADMIN')")
    public ResponseEntity<ObservabilityService.Snapshot> summary() {
        return ResponseEntity.ok().header("Cache-Control", "no-store").body(service.summary());
    }
}
