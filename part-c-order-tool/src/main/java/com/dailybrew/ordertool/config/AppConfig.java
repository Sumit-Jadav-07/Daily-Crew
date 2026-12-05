package com.dailybrew.ordertool.config;

import java.time.Clock;
import java.time.LocalDateTime;
import java.time.ZoneId;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class AppConfig {

    /**
     * The "now" used by the 7-day flag.
     *
     * <p>Default is the system clock. Setting {@code dailybrew.now} pins it, which
     * makes the flag tests deterministic and lets a demo show the queue as it
     * looked on a given day.
     */
    @Bean
    public Clock clock(@Value("${dailybrew.now:}") String fixedNow) {
        if (fixedNow == null || fixedNow.isBlank()) {
            return Clock.systemDefaultZone();
        }
        ZoneId zone = ZoneId.systemDefault();
        return Clock.fixed(LocalDateTime.parse(fixedNow).atZone(zone).toInstant(), zone);
    }
}
