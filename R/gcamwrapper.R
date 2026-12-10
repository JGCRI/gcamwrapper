#' @useDynLib gcamwrapper
#' @importFrom Rcpp sourceCpp
NULL

#' @importFrom Rcpp loadModule
loadModule("gcam_module", TRUE)

#' Create GCAM instance
#' @param configuration (string) The configuration XML to use.
#' @param workdir (string) The working directory to use which may be important if the
#' paths in \code{configuration} are relative.
#' @return GCAM instance
#' @export
create_and_initialize <- function(configuration = "configuration.xml", workdir = ".") {
  setwd(workdir)
  new(gcam, configuration)
}

#' Run model period
#' @details This will run the given GCAM instance for all periods up
#' and including the given period.  Model periods which have already
#' been run will be kept track of and will not be run again.  HOWEVER,
#' we do not attempt to keep track of if those model periods are "dirty"
#' such as if a user has called `set_data` in such a way that would invalidate
#' that solution.  Users can supply a call back function which will be called
#' after initCalc and before solving.  Such a call back could be necessary if
#' if data a user wanted to set would have been overridden during initializations.
#' @param gcam (gcam) An initialized GCAM instance
#' @param period (integer) The GCAM model period to run up to or the
#" `get_current_period` + 1 if \code{NULL}
#' @param post_init_calback (function) A call back function
#' @param ... Additional params to pass to the callback function
#' @return GCAM instance
#' @importFrom Rcpp cpp_object_initializer
#' @export
run_period <- function(gcam, period = NULL, post_init_calback = NULL, ...) {
  if(is.null(period)) {
      period <- get_current_period(gcam) + 1
  }

  if(is.null(post_init_calback)) {
    # if we are not running a call back function just do the whole thing together
    # which will generate less confusing log messages
    gcam$run_period(period)
  } else {
    # otherwise we will need to partition the calls
    # if we are not already at period the log messages may be confusing as it will
    # show as running period-1 then a seperate running period
    gcam$run_period_pre(period, TRUE)
    post_init_calback(gcam, ...)
    gcam$run_period_post(period, TRUE)
  }

  invisible(gcam)
}

#' Set some aribtrary data into GCAM
#' @details Use GCAM Fusion to set some table of data into GCAM.
#' @param gcam (gcam) An initialized GCAM instance
#' @param data (data.frame) A data.frame with the data to set
#' @param query (string) A GCAM fusion-ish search path to determine where to set the data.
#' @param query_params (list[string] -> array(string)) User options to translate placeholder
#' @return GCAM instance
#' @export
set_data <- function(gcam, data, query, query_params = list()) {
  # replace any potential place holders in the query with the query params
  query <- apply_query_params(query, query_params, FALSE)

  gcam$set_data(data, query)
}

#' Set some aribtrary data into GCAM using an optimized routine
#' @details Note this optimized routine is only suitable for exact matching and could be
#' slower than the general `set_data` in cases where the given data matches a small fraction
#' of possible values in GCAM.  Under the hood this method essentially uses the given query
#' to perform a `get_data` call, then does a left join (essentially, using hashes for speed)
#' on those queried values with the supplied data frame to match in the new values to set
#' back into GCAM.
#' @param gcam (gcam) An initialized GCAM instance
#' @param data (data.frame) A data.frame with the data to set
#' @param query (string) A GCAM fusion-ish search path to determine where to set the data.
#' @param query_params (list[string] -> array(string)) User options to translate placeholder
#' @return GCAM instance
#' @export
set_data_fast <- function(gcam, data, query, query_params = list()) {
  # replace any potential place holders in the query with the query params
  # note for set_data_fast we use the query to essentially do a get_data call
  # so call apply_query_params accordingly
  query <- apply_query_params(query, query_params, TRUE)

  gcam$set_data_fast(data, query)
}

#' Get some arbitrary data out of GCAM
#' @details Use GCAM Fusion to get some table of data out of GCAM.
#' @param gcam (gcam) An initialized GCAM instance
#' @param query (string) A GCAM fusion-ish search path to determine where to get the data.
#' @param query_params (list[string] -> array(string)) User options to translate placeholder
#' expressions in query should it have any.
#' @return A tibble containing the requested data
#' @export
#' @importFrom dplyr group_by_at vars summarize_at ungroup as_tibble
#' @importFrom magrittr %>%
get_data <- function(gcam, query, query_params = list()) {
  units <- attr(query, 'units')
  # replace any potential place holders in the query with the query params
  query <- apply_query_params(query, query_params, TRUE)

  data <- gcam$get_data(query)
  # The data comming out of gcam is unaggregated so we will need to do that now
  # first figure out what the "value" column is, group by everything else, and summarize
  col_names <- names(data)
  value_col <- ifelse(col_names[length(col_names)] == "year", col_names[length(col_names)-1], col_names[length(col_names)])
  group_cols <- col_names[col_names != value_col]
  as_tibble(data) %>%
    group_by_at(vars(group_cols)) %>%
    summarize_at(vars(value_col), list(sum)) %>%
    ungroup() -> ret
  if(!is.null(units)) {
      attr(ret, 'units') <- units
  }

  ret
}

#' Get the last run GCAM model period
#' @param gcam (gcam) An initialized GCAM instance
#' @return (integer) The last period used in `run_to_period` wheter it succeeded or failed
#' @export
get_current_period <- function(gcam) {
    gcam$get_current_period()
}

#' Get the last run GCAM model year
#' @param gcam (gcam) An initialized GCAM instance
#' @return (integer) The last period used in `run_to_period` wheter it
#" succeeded or failed but converted to year
#' @export
get_current_year <- function(gcam) {
    convert_period_to_year(gcam, get_current_period(gcam))
}

#' Convert from a GCAM model period to year
#' @param gcam (gcam) An initialized GCAM instance
#' @param period (integer vector) The model period to convert to year
#' @return (integer vector) The corresponding model year
#' @export
convert_period_to_year <- function(gcam, period) {
    if(length(period) == 0) {
        ret <- c()
    } else if(length(period) == 1) {
        ret <- gcam$convert_period_to_year(period)
    } else {
        ret <- sapply(period, function(per) {
                  convert_period_to_year(gcam, per)
                })
    }

    ret
}

#' Convert from a GCAM model year to model period
#' @param gcam (gcam) An initialized GCAM instance
#' @param year (integer vector) The model year to convert to period
#' @return (integer vector) The corresponding model period
#' @export
convert_year_to_period <- function(gcam, year) {
    if(length(year) == 0) {
        ret <- c()
    } else if(length(year) == 1) {
        ret <- gcam$convert_year_to_period(year)
    } else {
        ret <- sapply(year, function(yr) {
                  convert_year_to_period(gcam, yr)
                })
    }

    ret
}

#' Write the full results to an XML Database
#' @details At the moment all of the options governing XML Database output are
#' locked into the values set in the \code{configuration} as well as the
#' \code{XMLDBDriver.properties} file.
#' @param gcam (gcam) An initialized GCAM instance
#' @param xmldb_location (string) Override the location to write the XMLDB if non-empty
#' @return (string) The XMLDB location, particuarly useful if relying on defaults from the config.
#' @export
print_xmldb <- function(gcam, xmldb_location = "") {
  gcam$print_xmldb(xmldb_location)
}

#' Set a new restart period
#' @details Utilizing restart files can be helpful to skip re-solving periods. However users should
#' be careful to note that parameters marked as STATE also get reset by restart files even if we
#' attempted to reset them via set_data
#' @param gcam (gcam) An initialized GCAM instance
#' @param restart_period (int) The new restart period to set
#' @return (int) The original period, particuarly useful if relying on defaults from the config.
#' @export
set_restart_period <- function(gcam, restart_period) {
  gcam$set_restart_period(restart_period)
}

#' Get the scenario name
#' @param gcam (gcam) An initialized GCAM instance
#' @return (string) The name of the scenario
#' @export
get_scenario_name <- function(gcam) {
  gcam$get_scenario_name()
}

#' Set the scenario name
#' @param gcam (gcam) An initialized GCAM instance
#' @param name (string) The name of the scenario to set
#' @export
set_scenario_name <- function(gcam, name) {
  gcam$set_scenario_name(name)
}

#' Create a solution debugging object
#' @details Create a solution debugging object which can be used a single
#' evaluation of the model and see how it affects prices, supplies,
#' and demands amongst other things.
#' @param gcam (gcam) An initialized GCAM instance
#' @param period (integer) GCAM model period to create the debugger or if NULL
#' use the last run model period.
#' @param market_filter (string) A \code{<solution-info-filter>} string in the same
#' format as in the solver config XML.  The default is "solvable".
#' @return A SolutionDebugger object
#' @export
create_solution_debugger <- function(gcam, period = NULL, market_filter = "solvable") {
  if(is.null(period)) {
      period <- get_current_period(gcam)
  }
  gcam$create_solution_debugger(period, market_filter)
}

#' Gets the prices
#' @details Gets the prices of solvable markets as an array with market names
#' as the index.
#' @param sd (SolutionDebugger) A SolutionDebugger instance
#' @param scaled (boolean) If the prices should be returned in the scaled form (native
#' to the solver) or unscaled (native to the model)
#' @return An array of prices indexed by market name.
#' @export
get_prices <- function(sd, scaled) {
  sd$get_prices(scaled)
}

#' Gets the F(x)
#' @details Gets the F(X), or supply - demand, of solvable markets as an array
#' with market names as the index.
#' @param sd (SolutionDebugger) A SolutionDebugger instance
#' @return An array of F(x) indexed by market name.
#' @export
get_fx <- function(sd) {
  sd$get_fx()
}

#' Gets the supplies
#' @details Gets the supply of solvable markets as an array with market names
#' as the index.
#' @param sd (SolutionDebugger) A SolutionDebugger instance
#' @param scaled (boolean) If the supply should be returned in the scaled form (native
#' to the solver) or unscaled (native to the model).
#' @return An array of supplies indexed by market name.
#' @export
get_supply <- function(sd, scaled) {
  sd$get_supply(scaled)
}

#' Gets the demands
#' @details Gets the demand of solvable markets as a Series with market names
#' as the index.
#' @param sd (SolutionDebugger) A SolutionDebugger instance
#' @param scaled (boolean) If the demands should be returned in the scaled form (native
#' to the solver) or unscaled (native to the model).
#' @return An array of demands indexed by market name.
#' @export
get_demand <- function(sd, scaled) {
  sd$get_demand(scaled)
}

#' Gets the price scale factor
#' @details Gets the price scale factor which attempts to normalize GCAM prices
#' to ideally be around 1.
#' @param sd (SolutionDebugger) A SolutionDebugger instance
#' @return An array of price scale factors indexed by market name.
#' @export
get_price_scale_factor <- function(sd) {
  sd$get_price_scale_factor()
}

#' Gets the quantity scale factor
#' @details Gets the quantity scale factor which attempts to normalize GCAM supplies
#' and demands to ideally be around 1.
#' @param sd (SolutionDebugger) A SolutionDebugger instance
#' @return An array of supply/demand scale factors indexed by market name.
#' @export
get_quantity_scale_factor <- function(sd) {
  sd$get_quantity_scale_factor()
}

#' Reset the price and quantity scale factors
#' @details Note, this may invalidate scaled prices / quantities a user may have already stored
#' and they should re-create them after calling this method
#' @param sd (SolutionDebugger) A SolutionDebugger instance
#' @param price_scale  A new vector of price scalers to set.
#' @param quantity_scale  A new vector of quantity scalers to set.
#' @export
reset_scales <- function(sd, price_scale, quantity_scale) {
  sd$reset_scales(price_scale, quantity_scale)
}

#' Sets an array of prices into the model
#' @details Sets an aray of prices into the model but does not immediately evaluate them.
#' @param sd (SolutionDebugger) A SolutionDebugger instance
#' @param prices (numeric array) An array of prices to be set.
#' @param scaled (boolean) If the given prices are already scaled or not.  If they are not
#' they will be before getting set into the solver.
#' @export
set_prices <- function(sd, prices, scaled) {
  sd$set_prices(prices, scaled)
}

#' Evaluate the model at the given prices
#' @details Sets an array of prices into the model and evaluate them and returns the
#' resulting F(x).
#' @param sd (SolutionDebugger) A SolutionDebugger instance
#' @param prices (numeric array) An array of prices to be set.
#' @param scaled (boolean) If the given prices are already scaled or not.  If they are not
#' they will be before getting set into the solver.
#' @param reset (boolean) If the STATE of the model should be reset after doing this evaluation.
#' @return An array of the F(x) which results from the evaluation.
#' @export
evaluate <- function(sd, prices, scaled, reset) {
  sd$evaluate(prices, scaled, reset)
}

#' Sets a single price into the model and evaluate it
#' @details Sets a single price into the model and evaluate it and returns the resulting F(x).
#' This is similar to calling evauluation with reset = True however it can optimize
#' by knowing only a single market is changing and therefore only calculate the subset
#' of the model which is affected which can be significantly faster to evaluate.
#' @param sd (SolutionDebugger) A SolutionDebugger instance
#' @param price (numeric) A price to be set.
#' @param index (integer) An R based index (i.e. starts at 1) at which to update the price.
#' @param scaled (boolean) If the given price is already scaled or not.  If it is not
#' it will be before getting set into the solver.
#' @return An array of the F(x) which results from the evaluation.
#' @export
evaluate_partial <- function(sd, price, index, scaled) {
  # the C++ will be expecting a zero based index so adjust here
  sd$evaluate_partial(price, index-1, scaled)
}

#' Calculates the Jacobian matrix
#' @details Calculates the Jacobian matrix from the set of prices currently set in
#' the solver.  This is a finite difference derivative for each market
#' represented by column.
#' @param sd (SolutionDebugger) A SolutionDebugger instance
#' @return A matrix where the column and rows are indexed by market names.
#' @export
calc_derivative <- function(sd) {
  sd$calc_derivative()
}

#' Get the "correction" slope
#' @details Get the "correction" slope, which is used by the solver to give
#' continous behavior when a price for a market falls below the
#' "lower bound supply" price, or the price below which GCAM would
#' produce no supply.  The idea being to add a negative supply to
#' ensure there is always continous behavior and we would ideally match
#' the slope to what it was just above the "lower bound price" so the
#' solver can move back into the proper range of prices.
#' @param sd (SolutionDebugger) A SolutionDebugger instance
#' @return An array of the correction slope indexed by market name.
#' @export
get_slope <- function(sd) {
  sd$get_slope()
}

#' Set the "correction" slope
#' @details Set the "correction" slope array into the model.
#' @param sd (SolutionDebugger) A SolutionDebugger instance
#' @param slope (numeric array) An array of negative correction slopes to be set.
#' @export
set_slope <- function(sd, slope) {
  sd$set_slope(slope)
}
