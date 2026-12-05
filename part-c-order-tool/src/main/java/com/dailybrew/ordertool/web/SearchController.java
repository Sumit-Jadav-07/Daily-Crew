package com.dailybrew.ordertool.web;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.dailybrew.ordertool.domain.SearchResult;
import com.dailybrew.ordertool.service.SearchService;

@RestController
@RequestMapping("/api")
public class SearchController {

    private final SearchService search;

    public SearchController(SearchService search) {
        this.search = search;
    }

    /**
     * One search box: phone, order ID or AWB.
     *
     * <p>An unknown key is a 200 with {@code matchedBy: "NONE"}, not a 404. "No
     * customer with that number" is a normal answer support needs to see, and a
     * 404 would make the page treat it as a broken request.
     */
    @GetMapping("/search")
    public SearchResult search(@RequestParam("q") String query) {
        return search.search(query);
    }
}
