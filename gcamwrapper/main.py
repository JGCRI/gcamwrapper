import gcam_module
from os import chdir
from pandas import DataFrame, Series
from gcamwrapper.query_library import apply_query_params
import numpy as np
import warnings


class Gcam(gcam_module.gcam):
    """A wrapper around GCAM to interactively run a scenario and use
       GCAMFusion capabilities to get/set arbitrary data from a running
       instance.
    """

    def __init__(self, configuration="configuration.xml", workdir="."):
        """ Create GCAM instance

        :param configuration: The configuration XML to use.
        :type configuration: str
        :param workdir: The working directory to use which may be important if the paths
                        in `configuration` are relative.
        :type workdir: str
        """

        chdir(workdir)
        super(Gcam, self).__init__(configuration)

    def run_period(self, period=None, post_init_calback=None):
        """ Run GCAM up to and including some model period.
            Model periods which have already been run will be kept track
            of and will not be run again.  HOWEVER, we do not attempt to
            keep track of if those model periods are "dirty" such as if
            a user has called `set_data` in such a way that would invalidate
            that solution.

        :param period: The model period to run or the `get_current_period` + 1
                       if None
        :type period: int
        """

        if period is None:
            period = self.get_current_period() + 1

        if post_init_calback is None:
           # if we are not running a call back function just do the whole thing together
           # which will generate less confusing log messages
           super(Gcam, self).run_period(period)
        else:
           # otherwise we will need to partition the calls
           # if we are not already at period the log messages may be confusing as it will
           # show as running period-1 then a seperate running period
           super(Gcam, self).run_period_pre(period, True)
           post_init_calback(self)
           super(Gcam, self).run_period_post(period, True)

    def get_data(self, query, *args, **kwargs):
        """Queries for arbitrary data from a running instance of GCAM.

        :param query:   GCAM fusion query
        :type query:    str
        :param *args: User options to translate placeholder expressions which will
                      will be added to the kwargs as dict(arg: None)
        :type *args:  str
        :param **kargs: User options to translate placeholder expressions which will
                        get combined with *args and passed on to apply_query_params
        :type **kargs:  key = arrary(str)

        :returns:       DataFrame with the query results.

        """

        units = query.units if hasattr(query, "units") else None
        # fold args into kwargs by using the value as the key and the implict value is None
        for arg in args:
            kwargs[arg] = None

        # replace any potential place holders in the query with the query params
        query = apply_query_params(query, kwargs, True)

        data_dict = super(Gcam, self).get_data(query)
        data_df = DataFrame(data_dict)
        # The data comming out of gcam is unaggregated so we will need to do that now
        # first figure out what the "value" column is, group by everything else, and summarize
        # TODO: decide on failure mode when no results
        cols = data_df.columns
        value_col = cols[-2] if cols[-1] == "year" else cols[-1]
        data_df = data_df.groupby(cols.drop(value_col).to_list(), as_index=False).sum()
        if units is not None:
            # Attempting to attach meta data to the data frame will generate a warning:
            # Pandas doesn't allow columns to be created via a new attribute name
            # We are of course not trying to generate a new column so the warning
            # is not relevant, thus an explict ignore is needed
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                data_df.meta = {'units': units}
        return data_df

    def set_data(self, data_df, query, *args, **kwargs):
        """Changes arbitrary data in a running instance of GCAM.

        :param data_df:     DataFrame of data to set
        :type data_df:      DataFrame
        :param query:       GCAM fusion query
        :type query:        str
        :param *args: User options to translate placeholder expressions which will
                      will be added to the kwargs as dict(arg: None)
        :type *args:  str
        :param **kargs: User options to translate placeholder expressions which will
                        get combined with *args and passed on to apply_query_params
        :type **kargs:  key = arrary(str)

        """

        # fold args into kwargs by using the value as the key and the implict value is None
        for arg in args:
            kwargs[arg] = None

        # replace any potential place holders in the query with the query params
        query = apply_query_params(query, kwargs, False)

        # we need to transform the data from a DataFrame to a dict where the column
        # name key maps to the column as a numpy array
        data_dict = dict()
        for key, value in data_df.items():
            data_as_numpy = value.to_numpy()
            if data_as_numpy.dtype == np.int64:
                data_as_numpy = data_as_numpy.astype(np.int32)
                if key != "year" and key != "period":
                    warnings.warn(f"Implict conversion to int32 for {key} may result in loss of data")
            data_dict[key] = data_as_numpy
        super(Gcam, self).set_data(data_dict, query)

    def set_data_fast(self, data_df, query, *args, **kwargs):
        """Set some aribtrary data into GCAM using an optimized routine
           Note this optimized routine is only suitable for exact matching and could be
           slower than the general `set_data` in cases where the given data matches a small fraction
           of possible values in GCAM.  Under the hood this method essentially uses the given query
           to perform a `get_data` call, then does a left join (essentially, using hashes for speed)
           on those queried values with the supplied data frame to match in the new values to set
           back into GCAM.

        :param data_df:     DataFrame of data to set
        :type data_df:      DataFrame
        :param query:   GCAM fusion query
        :type query:    str
        :param *args: User options to translate placeholder expressions which will
                      will be added to the kwargs as dict(arg: None)
        :type *args:  str
        :param **kargs: User options to translate placeholder expressions which will
                        get combined with *args and passed on to apply_query_params
        :type **kargs:  key = arrary(str)

        :returns:       DataFrame with the query results.

        """

        # fold args into kwargs by using the value as the key and the implict value is None
        for arg in args:
            kwargs[arg] = None

        # replace any potential place holders in the query with the query params
        query = apply_query_params(query, kwargs, True)

        # we need to transform the data from a DataFrame to a dict where the column
        # name key maps to the column as a numpy array
        data_dict = dict()
        for key, value in data_df.items():
            data_as_numpy = value.to_numpy()
            if data_as_numpy.dtype == np.int64:
                data_as_numpy = data_as_numpy.astype(np.int32)
                if key != "year" and key != "period":
                    warnings.warn(f"Implict conversion to int32 for {key} may result in loss of data")
            data_dict[key] = data_as_numpy
        super(Gcam, self).set_data_fast(data_dict, query)

    def get_current_period(self):
        """Get the last run GCAM model period

        :returns: The last period used in `run_to_period` wheter it succeeded or failed
        """

        return super(Gcam, self).get_current_period()

    def get_current_year(self):
        """Get the last run GCAM model year

        :returns: The last period used in `run_to_period` wheter it succeeded or failed but converted to year
        """

        return self.convert_period_to_year(self.get_current_period())

    def convert_period_to_year(self, period):
        """Convert from a GCAM model period to year

        :param period: The model period to convert to year
        :type period: integer or list of integer

        :returns: The corresponding model year(s)
        """

        if type(period) == int:
            return super(Gcam, self).convert_period_to_year(period)
        else:
            return list(map(lambda x: self.convert_period_to_year(x), period))

    def convert_year_to_period(self, year):
        """Convert from a GCAM model year to model period

        :param year: The model year to convert to period
        :type year:integer or list of integer

        :returns: The corresponding model period(s)
        """

        if type(year) == int:
            return super(Gcam, self).convert_year_to_period(year)
        else:
            return list(map(lambda x: self.convert_year_to_period(x), year))

    def print_xmldb(self, xmldb_location = ""):
        """Write the full results to an XML Database
           At the moment all of the options governing XML Database output are
           locked into the values set in the `configuration` as well as the
           `XMLDBDriver.properties` file.

        :param xmldb_location: Override the location to write the XMLDB if non-empty
        :type xmldb_location: str

        :returns: The XMLDB location, particuarly useful if relying on defaults from the config
        """

        return super(Gcam, self).print_xmldb(xmldb_location)

    def set_restart_period(self, restart_period):
        """Set a new restart period
           Utilizing restart files can be helpful to skip re-solving periods. However users should
           be careful to note that parameters marked as STATE also get reset by restart files even if we
           attempted to reset them via set_data.

        :param restart_period: The new restart period to set
        :type restart_period: integer

        :returns: The original period, particuarly useful if relying on defaults from the config
        """

        return super(Gcam, self).set_restart_period(restart_period)

    def get_scenario_name(self):
        """Get the scenario name

        :returns: The name of the scenario
        """

        return super(Gcam, self).get_scenario_name()

    def set_scenario_name(self, name):
        """Set the scenario name

        :param name: The name of the scenario to set
        :type name: str
        """

        super(Gcam, self).set_scenario_name(name)


    def create_solution_debugger(self, period=None, market_filter="solvable"):
        """Create a solution debugging object which can be used a single
           evaluation of the model and see how it affects prices, supplies,
           and demands amongst other things..

        :param period:   GCAM model period to create the debugger
        :type period:    integer
        :param market_filter: A `<solution-info-filter>` string in the same
                              format as in the solver config XML.  The default is "solvable".
        :type market_filter:  str

        :returns:        A SolutionDebugger object

        """

        if period is None:
            period = self.get_current_period()
        sd = super(Gcam, self).create_solution_debugger(period, market_filter)
        sd.__class__ = SolutionDebugger
        return sd


class SolutionDebugger (gcam_module.SolutionDebugger):
    """An object that exposes certain parts of the GCAM solver allowing users
       to debug solution issues or just arbitrarily poke the model and see what
       happens.
    """

    def get_prices(self, scaled):
        """Gets the prices of solvable markets as a Series with market names
           as the index.

        :param scaled:  If the prices should be returned in the scaled form (native
                        to the solver) or unscaled (native to the model).
        :type scaled:   boolean

        :returns:       A Series of prices indexed by market name.

        """

        return Series(super(SolutionDebugger, self).get_prices(scaled),
                      super(SolutionDebugger, self).get_market_names())

    def get_fx(self):
        """Gets the F(X), or supply - demand, of solvable markets as a Series
           with market names as the index.

        :returns:       A Series of F(x) indexed by market name.

        """

        return Series(super(SolutionDebugger, self).get_fx(),
                      super(SolutionDebugger, self).get_market_names())

    def get_supply(self, scaled):
        """Gets the supply of solvable markets as a Series with market names
           as the index.

        :param scaled:  If the supply should be returned in the scaled form (native
                        to the solver) or unscaled (native to the model).
        :type scaled:   boolean

        :returns:       A Series of supplies indexed by market name.

        """

        return Series(super(SolutionDebugger, self).get_supply(scaled),
                      super(SolutionDebugger, self).get_market_names())

    def get_demand(self, scaled):
        """Gets the demand of solvable markets as a Series with market names
           as the index.

        :param scaled:  If the demands should be returned in the scaled form (native
                        to the solver) or unscaled (native to the model).
        :type scaled:   boolean

        :returns:       A Series of demands indexed by market name.

        """

        return Series(super(SolutionDebugger, self).get_demand(scaled),
                      super(SolutionDebugger, self).get_market_names())

    def get_price_scale_factor(self):
        """Gets the price scale factor which attempts to normalize GCAM prices
           to ideally be around 1.

        :returns:   A Series of price scale factors indexed by market name.

        """

        return Series(super(SolutionDebugger, self).get_price_scale_factor(),
                      super(SolutionDebugger, self).get_market_names())

    def get_quantity_scale_factor(self):
        """Gets the quantity scale factor which attempts to normalize GCAM supplies
           and demands to ideally be around 1.

        :returns:   A Series of supply/demand scale factors indexed by market name.

        """

        return Series(super(SolutionDebugger, self).get_quantity_scale_factor(),
                      super(SolutionDebugger, self).get_market_names())

    def reset_scales(self, price_scale, quantity_scale):
        """Reset the price and quantity scale factors.
           Note, this may invalidate scaled prices / quantities a user may have already stored
           and they should re-create them after calling this method.

        :param price_scale:  A new vector of price scalers to set.
        :type price_scale: Series
        :param quantity_scale:  A new vector of quantity scalers to set.
        :type quantity_scale: Series

        """

        super(SolutionDebugger, self).reset_scales(price_scale.to_numpy(), quantity_scale.to_numpy())


    def set_prices(self, prices, scaled):
        """Sets a Series of prices into the model but does not immediately evaluate them.

        :param prices:  A Series of prices to be set.
        :type prices:   Series
        :param scaled:  If the given prices are already scaled or not.  If they are not
                        they will be before getting set into the solver.
        :type scaled:   boolean

        """

        super(SolutionDebugger, self).set_prices(prices.to_numpy(), scaled)

    def evaluate(self, prices, scaled, reset):
        """Sets a Series of prices into the model and evaluate them and returns the
           resulting F(x).

        :param prices:  A Series of prices to be set.
        :type prices:   Series
        :param scaled:  If the given prices are already scaled or not.  If they are not
                        they will be before getting set into the solver.
        :type scaled:   boolean
        :param reset:   If the STATE of the model should be reset after doing this evaluation.
        :type reset:    boolean

        :returns:   A Series of the F(x) which results from the evaluation.

        """

        return Series(super(SolutionDebugger, self).evaluate(prices.to_numpy(), scaled, reset),
                      super(SolutionDebugger, self).get_market_names())

    def evaluate_partial(self, price, index, scaled):
        """Sets a single price into the model and evaluate it and returns the resulting F(x).
           This is similar to calling evauluation with reset = True however it can optimize
           by knowing only a single market is changing and therefore only calculate the subset
           of the model which is affected which can be significantly faster to evaluate.

        :param price:   A price to be set.
        :type price:    double
        :param index:   The numeric offset in which to set the price.
        :type scaled:   integer
        :param scaled:  If the given price is already scaled or not.  If it is not
                        it will be before getting set into the solver.
        :type scaled:   boolean

        :returns:   A Series of the F(x) which results from the evaluation.

        """

        return Series(super(SolutionDebugger, self).evaluate_partial(price, index, scaled),
                      super(SolutionDebugger, self).get_market_names())

    def calc_derivative(self):
        """Calculates the Jacobian matrix from the set of prices currently set in
           the solver.  This is a finite difference derivative for each market
           represented by column.

        :returns:   A DataFrame, matrix where the column and rows are indexed by
                    market names.
        """

        return DataFrame(super(SolutionDebugger, self).calc_derivative(),
                         index=super(SolutionDebugger, self).get_market_names(),
                         columns=super(SolutionDebugger, self).get_market_names())

    def get_slope(self):
        """Get the "correction" slope, which is used by the solver to give
           continous behavior when a price for a market falls below the
           "lower bound supply" price, or the price below which GCAM would
           produce no supply.  The idea being to add a negative supply to
           ensure there is always continous behavior and we would ideally match
           the slope to what it was just above the "lower bound price" so the
           solver can move back into the proper range of prices.

        :returns:   A Series of the correction slope indexed by market name.

        """

        return Series(super(SolutionDebugger, self).get_slope(),
                      super(SolutionDebugger, self).get_market_names())

    def set_slope(self, slope):
        """ Set the "correction" slope Series into the model.

        :param slope:   A Series of negative correction slopes to be set.
        :type slope:    Series

        """

        super(SolutionDebugger, self).set_slope(slope.to_numpy())

