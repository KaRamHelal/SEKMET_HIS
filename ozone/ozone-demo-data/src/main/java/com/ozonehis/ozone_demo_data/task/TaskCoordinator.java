/*
 * Copyright © 2025, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.ozone_demo_data.task;

import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.IntConsumer;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.ApplicationContext;
import org.springframework.context.ApplicationListener;
import org.springframework.stereotype.Component;

@Slf4j
@Component
@RequiredArgsConstructor
public class TaskCoordinator implements ApplicationListener<ApplicationReadyEvent> {

    private final List<TaskExecutor> taskExecutors;

    private final ApplicationContext applicationContext;

    /** Ends the process with the run's exit code; tests replace it so the test JVM survives. */
    IntConsumer exitHook = System::exit;

    @Override
    public void onApplicationEvent(ApplicationReadyEvent event) {
        executeTasks();
    }

    private void executeTasks() {
        // Only count enabled tasks
        int enabledTaskCount =
                (int) taskExecutors.stream().filter(TaskExecutor::isEnabled).count();

        CountDownLatch latch = new CountDownLatch(enabledTaskCount);
        AtomicBoolean failed = new AtomicBoolean(false);

        taskExecutors.forEach(task -> {
            new Thread(() -> {
                        if (task.isEnabled()) {
                            log.info("Executing task: {}", task.getClass().getSimpleName());
                            try {
                                task.executeAsync(latch);
                            } catch (Exception e) {
                                failed.set(true);
                                log.error(
                                        "Error executing task {}: {}",
                                        task.getClass().getSimpleName(),
                                        e.getMessage(),
                                        e);
                            }
                        } else {
                            log.info(
                                    "Task {} is disabled. Skipping execution.",
                                    task.getClass().getSimpleName());
                        }
                    })
                    .start();
        });

        new Thread(() -> {
                    try {
                        latch.await();
                        log.info("All tasks completed. Shutting down the application.");
                        exitHook.accept(SpringApplication.exit(applicationContext, () -> failed.get() ? 1 : 0));
                    } catch (InterruptedException e) {
                        Thread.currentThread().interrupt();
                        log.error("Task execution interrupted", e);
                    }
                })
                .start();
    }
}
