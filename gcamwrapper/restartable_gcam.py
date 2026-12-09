from gcamwrapper.main import Gcam
from gcamwrapper.query_library import apply_query_params
from os import chdir

from gcam_config import GcamConfig
from xxhash import xxh32
from scalable import ObjectType, hash_to_bytes, SEED
import tempfile

class RestartableGcam(Gcam):
    """A wrapper around the wrapper around GCAM! So we can "pickle" it.
    """

    def __init__(self, configuration="configuration.xml", workdir="."):
        """ Create GCAM instance

        :param configuration: The configuration XML to use.
        :type configuration: str
        :param workdir: The working directory to use which may be important if the paths
                        in `configuration` are relative.
        :type workdir: str
        """

        self.workdir = workdir
        if not isinstance(configuration, GcamConfig):
            configuration = GcamConfig(configuration)
        self.config = configuration
        self.commands = []
        chdir(workdir)
        configTempFile = tempfile.NamedTemporaryFile(mode='wb', delete_on_close=False)
        self.config.save_xml(configTempFile)
        configTempFile.close()
        super(RestartableGcam, self).__init__(configTempFile.name)

    __getstate_manages_dict__ = 1

    def __getstate__(self):
        state=dict(workdir = self.workdir,
                   config = self.config,
                   config_hash = hash(self.config),
                   commands = self.commands)
        return state

    def __getinitargs__(self):
        return (self.config, self.workdir)

    def __setstate__(self, state):
        #self.workdir = state.workdir
        #self.config = state.config
        #chdir(self.workdir)
        #super(RestartableGcam, self).__init__(self.config)
        if state['config_hash'] != hash(self.config):
            raise Exception('The hash of the config / XML inputs has changed, restart would be unreliable')
        self.commands = state['commands']
        self.replay_commands(self.commands)

    def replay_commands(self, commands):
        for c in commands:
            if c['command'] == 'run_period':
                super().run_period_pre_restart(c['period'], c['restart'])
                super().run_period_post(c['period'])
            elif c['command'] == 'set_data':
                super().set_data(c['data_df'], c['query'])
            elif c['command'] == 'set_scenario_name':
                super().set_scenario_name(c['name'])
            else:
                raise Exception(f"Unknown restart command: {c}")

    def __sizeof__(self):
        # TODO: we want to return a large size here to encourage dask to avoid
        # moving GCAM instance because while it should be possible with a RestartableGcam
        # it is still.. well large
        # ideally we would calculate the actual size here but won't be trivial
        return 8 * 1024**3

    def __hash__(self):
        # Note: explicitly not including workdir in the hash as using a different
        # one in an of itself should be fine as long as the inputs resolve to the
        # same hash which the config will take care of checking
        x = xxh32(seed=SEED)
        x.update(hash_to_bytes(hash(self.config)))
        x.update(hash_to_bytes(hash(ObjectType(self.commands))))
        return x.intdigest()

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

        #curr_command = dict(command="run_period", period=period)
        #super(RestartableGcam, self).run_period(period, post_init_calback)

        curr_period = self.get_current_period()+1
        # current period returns 0 even if it had not been run yet so we need to
        # detect and fix that
        if len(self.commands) == 0:
            curr_period = 0
        if period is None:
            period = curr_period
        if period < curr_period:
            curr_period = period
        while(curr_period <= period):
            curr_command = dict(command="run_period", period=curr_period)
            super().run_period_pre(curr_period)
            # TODO: post_init_calback ??
            #post_init_calback(self)
            restart = super().run_period_post_restart(curr_period)
            curr_command['restart'] = restart
            self.commands.append(curr_command)
            curr_period += 1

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

        curr_command = dict(command = "set_data", data_df = data_df, query = query)
        self.commands.append(curr_command)
        super(RestartableGcam, self).set_data(data_df, query)

    def set_restart_period(self, restart_period):
        """Set a new restart period
           Utilizing restart files can be helpful to skip re-solving periods. However users should
           be careful to note that parameters marked as STATE also get reset by restart files even if we
           attempted to reset them via set_data.

        :param restart_period: The new restart period to set
        :type restart_period: integer

        :returns: The original period, particuarly useful if relying on defaults from the config
        """

        # TODO: allow?
        return super(Gcam, self).set_restart_period(restart_period)

    def set_scenario_name(self, name):
        """Set the scenario name

        :param name: The name of the scenario to set
        :type name: str
        """

        curr_command = dict(command = "set_scenario_name", name=name)
        self.commands.append(curr_command)
        super(RestartableGcam, self).set_scenario_name(name)


